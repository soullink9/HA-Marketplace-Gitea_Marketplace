"""Asynchronous client for the Gitea REST API.

Only Gitea's REST API is used: no git commands, no shell. The client works
with any Gitea base URL, including a sub-path such as
https://example.com/gitea.

The access token is sent in the Authorization header and is never part of a
URL, a log line or an exception message.
"""

import asyncio
from collections.abc import AsyncIterator
import logging
from typing import Any
from urllib.parse import quote

import aiohttp
from yarl import URL

from .const import (
    DOWNLOAD_TIMEOUT_SECONDS,
    MAX_PAGES,
    MAX_RETRIES,
    MAX_RETRY_WAIT_SECONDS,
    PAGE_SIZE,
    REQUEST_TIMEOUT_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

# Answers that mean "try again in a moment" rather than "this is wrong".
RETRYABLE_STATUSES = {502, 503, 504}


class GiteaError(Exception):
    """Base class of every Gitea API error."""


class GiteaAuthError(GiteaError):
    """The token is missing, wrong or expired (HTTP 401)."""


class GiteaPermissionError(GiteaError):
    """The token is valid but may not read this (HTTP 403)."""


class GiteaNotFoundError(GiteaError):
    """The repository, ref or file does not exist, or is not visible (HTTP 404)."""


class GiteaRateLimitError(GiteaError):
    """Gitea or a proxy in front of it kept answering HTTP 429."""


class GiteaConnectionError(GiteaError):
    """Gitea could not be reached, or kept failing with a server error."""


class GiteaRedirectError(GiteaConnectionError):
    """Gitea answered an API request with a redirect, which is never followed.

    Usually the configured address is not the final one (http instead of
    https, a missing sub-path). Following it could send the token to another
    address, so the user is asked to enter the final address instead.
    """


class GiteaResponseError(GiteaError):
    """Gitea answered with something unexpected."""


def normalize_base_url(url: str) -> str:
    """Return the Gitea base URL without a trailing slash or /api/v1 suffix.

    People paste the address in many forms; this keeps one canonical form so
    the same server is always recognised as the same server.
    """
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith("/api/v1"):
        cleaned = cleaned[: -len("/api/v1")]
    return cleaned.rstrip("/")


def instance_id(base_url: str) -> str:
    """Return the identifier of a Gitea instance: host, port and path.

    It is part of every repository identifier, so repositories with the same
    owner and name on two Gitea servers never collide.
    """
    url = URL(normalize_base_url(base_url))
    host = url.host or ""
    if url.explicit_port:
        host = f"{host}:{url.port}"
    path = url.path.rstrip("/")
    return f"{host}{path}".lower()


# The parts of a Gitea file link: /<owner>/<repo>/(src|raw)/(branch|tag|commit)/<ref>/<path>.
GITEA_FILE_KINDS = ("src", "raw")
GITEA_REF_KINDS = ("branch", "tag", "commit")


def gitea_file(base_url: str, url: str) -> tuple[str, str, str, str] | None:
    """Split a Gitea file link into (owner, repository, ref, path).

    Returns None when the link isn't a file on the Gitea server at base_url.
    """
    base = URL(base_url)
    link = URL(url)
    if (link.scheme, link.host, link.port) != (base.scheme, base.host, base.port):
        return None
    base_parts = [part for part in base.path.split("/") if part]
    parts = [part for part in link.path.split("/") if part]
    if parts[: len(base_parts)] != base_parts:
        return None
    parts = parts[len(base_parts) :]
    # owner, repo, src|raw, branch|tag|commit, ref, path...
    if len(parts) < 6 or parts[2] not in GITEA_FILE_KINDS or parts[3] not in GITEA_REF_KINDS:
        return None
    return parts[0], parts[1], parts[4], "/".join(parts[5:])


def _quote(part: str) -> str:
    """Quote one path segment (owner, repository, ref or file path)."""
    return quote(part, safe="")


def _quote_path(path: str) -> str:
    """Quote a file path inside a repository, keeping its slashes."""
    return quote(path, safe="/")


class GiteaClient:
    """Talks to one Gitea server with one access token.

    GitHubClient (github.py) is the same client for GitHub: it changes only
    what differs between the two APIs, so everything above the client works
    with either.
    """

    # The server's name in messages, and the query parameter of the page size.
    forge = "Gitea"
    page_size_parameter = "limit"

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        token: str,
    ) -> None:
        """Set up the client.

        The session comes from Home Assistant (async_get_clientsession), which
        also decides whether certificates are verified.
        """
        self._session = session
        self.base_url = normalize_base_url(base_url)
        self._api_url = f"{self.base_url}/api/v1"
        self._token = token

    def file_from_url(self, url: str) -> tuple[str, str, str, str] | None:
        """Split a link to a file on this server into (owner, repository, ref, path).

        Returns None when the link isn't a file on this server. Blueprints use
        it to read their source through the API, with the token.
        """
        return gitea_file(self.base_url, url)

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"token {self._token}",
            "Accept": "application/json",
        }

    # ------------------------------------------------------------------
    # Low-level requests
    # ------------------------------------------------------------------

    async def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        timeout: int = REQUEST_TIMEOUT_SECONDS,
        accept: str | None = None,
    ) -> aiohttp.ClientResponse:
        """GET an API path, retrying rate limits and temporary failures.

        accept replaces the Accept header (GitHub serves raw files that way).
        Returns the response with its body still unread; the caller reads it.
        """
        url = f"{self._api_url}{path}"
        headers = self._headers if accept is None else {**self._headers, "Accept": accept}
        attempt = 0
        while True:
            attempt += 1
            try:
                response = await self._session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                    # The API never needs a redirect; one means the address
                    # is not the final one (see GiteaRedirectError).
                    allow_redirects=False,
                )
            except (aiohttp.ClientError, TimeoutError) as err:
                if attempt >= MAX_RETRIES:
                    # The exception text can hold the URL but never the
                    # token: the token only travels in a header.
                    raise GiteaConnectionError(
                        f"Could not reach {self.forge} at {self.base_url}: {type(err).__name__}"
                    ) from err
                await self._wait_before_retry(attempt, None)
                continue

            if response.status == 429:
                response.release()
                if attempt >= MAX_RETRIES:
                    raise GiteaRateLimitError(
                        f"{self.forge} at {self.base_url} is rate limiting requests; try again later"
                    )
                await self._wait_before_retry(attempt, response.headers.get("Retry-After"))
                continue

            if response.status in RETRYABLE_STATUSES:
                response.release()
                if attempt >= MAX_RETRIES:
                    raise GiteaConnectionError(f"{self.forge} at {self.base_url} answered HTTP {response.status}")
                await self._wait_before_retry(attempt, None)
                continue

            self._raise_for_status(response, path)
            return response

    @staticmethod
    async def _wait_before_retry(attempt: int, retry_after: str | None) -> None:
        """Wait before the next attempt: Retry-After if given, else back off."""
        wait = 2**attempt
        # Retry-After may also be an HTTP date; the back-off is close enough
        # in that rare case, so a value that isn't a number is ignored.
        if retry_after is not None and retry_after.strip().isdigit():
            wait = int(retry_after)
        wait = max(1, min(wait, MAX_RETRY_WAIT_SECONDS))
        _LOGGER.debug("Retrying Gitea request in %s seconds", wait)
        await asyncio.sleep(wait)

    def _raise_for_status(self, response: aiohttp.ClientResponse, path: str) -> None:
        """Turn an error status into the matching GiteaError."""
        status = response.status
        if status < 300:
            return
        response.release()
        if status < 400:
            raise GiteaRedirectError(
                f"{self.forge} answered {path} with a redirect (HTTP {status}); enter the final address"
            )
        if status == 401:
            raise GiteaAuthError(f"{self.forge} rejected the access token")
        if status == 403:
            raise GiteaPermissionError(f"No permission to read {path}")
        if status == 404:
            raise GiteaNotFoundError(f"Not found: {path}")
        raise GiteaResponseError(f"{self.forge} answered HTTP {status} for {path}")

    async def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = await self._request(path, params)
        try:
            return await response.json(content_type=None)
        except ValueError as err:
            raise GiteaResponseError(f"{self.forge} sent invalid JSON for {path}") from err

    async def _get_object(self, path: str) -> dict[str, Any]:
        """Return a JSON object (not a list or a bare value) from the API."""
        data = await self._get_json(path)
        if not isinstance(data, dict):
            raise GiteaResponseError(f"{self.forge} sent no JSON object for {path}")
        return data

    async def _get_paged(self, path: str, params: dict[str, Any] | None = None) -> AsyncIterator[dict[str, Any]]:
        """Yield every item of a paged list endpoint.

        Gitea pages with ?page=N&limit=M. Paging stops at the first short
        page, or when X-Total-Count says everything has been read, or at
        MAX_PAGES as a safety net against a server that never stops.
        """
        seen = 0
        for page in range(1, MAX_PAGES + 1):
            page_params = {**(params or {}), "page": page, self.page_size_parameter: PAGE_SIZE}
            response = await self._request(path, page_params)
            total = response.headers.get("X-Total-Count")
            try:
                body = await response.json(content_type=None)
            except ValueError as err:
                raise GiteaResponseError(f"{self.forge} sent invalid JSON for {path}") from err

            # Most list endpoints send a plain list; /repos/search wraps it
            # in {"ok": ..., "data": [...]}.
            items = body.get("data") if isinstance(body, dict) else body
            if not isinstance(items, list):
                raise GiteaResponseError(f"{self.forge} sent an unexpected list for {path}")

            for item in items:
                yield item
            seen += len(items)

            if len(items) < PAGE_SIZE:
                return
            if total is not None and total.isdigit() and seen >= int(total):
                return

    # ------------------------------------------------------------------
    # Account and repositories
    # ------------------------------------------------------------------

    async def get_user(self) -> dict[str, Any]:
        """Return the account the token belongs to (checks the token)."""
        return await self._get_object("/user")

    async def list_repositories(self) -> list[dict[str, Any]]:
        """Return the repositories of the account, private ones too.

        /user/repos covers repositories the account owns, collaborates on,
        or reaches through an organisation team. Public repositories of
        other accounts are not in it; list_public_repositories() has those.
        """
        return [item async for item in self._get_paged("/user/repos")]

    async def list_public_repositories(self) -> list[dict[str, Any]]:
        """Return every public repository on the server, of any account.

        /repos/search with is_private=false lists only public repositories,
        whoever owns them. Its pages wrap the list as {"ok": ..., "data": [...]}.
        """
        params = {"is_private": "false"}
        return [item async for item in self._get_paged("/repos/search", params)]

    async def get_repository(self, owner: str, name: str) -> dict[str, Any]:
        """Return a repository's metadata, including its permissions."""
        return await self._get_object(f"/repos/{_quote(owner)}/{_quote(name)}")

    async def get_branch(self, owner: str, name: str, branch: str) -> dict[str, Any]:
        """Return a branch and its latest commit."""
        return await self._get_object(f"/repos/{_quote(owner)}/{_quote(name)}/branches/{_quote(branch)}")

    async def list_tags(self, owner: str, name: str) -> list[dict[str, Any]]:
        """Return all tags, newest first."""
        path = f"/repos/{_quote(owner)}/{_quote(name)}/tags"
        return [item async for item in self._get_paged(path)]

    async def list_releases(self, owner: str, name: str) -> list[dict[str, Any]]:
        """Return all releases (drafts and pre-releases included), newest first.

        The release description is in each release's "body".
        """
        path = f"/repos/{_quote(owner)}/{_quote(name)}/releases"
        return [item async for item in self._get_paged(path)]

    async def list_directory(self, owner: str, name: str, path: str, ref: str) -> list[dict[str, Any]]:
        """Return the entries of a directory at a ref.

        An empty list means the directory does not exist at that ref.
        """
        api_path = f"/repos/{_quote(owner)}/{_quote(name)}/contents"
        if path:
            api_path = f"{api_path}/{_quote_path(path)}"
        try:
            body = await self._get_json(api_path, {"ref": ref})
        except GiteaNotFoundError:
            return []
        # Asking for a file instead of a directory returns one object.
        if not isinstance(body, list):
            return []
        return body

    async def get_file(self, owner: str, name: str, path: str, ref: str, max_bytes: int | None = None) -> bytes | None:
        """Return a file's raw content at a ref, or None if it doesn't exist.

        With max_bytes, a larger file raises GiteaResponseError instead of
        being read whole.
        """
        api_path = f"/repos/{_quote(owner)}/{_quote(name)}/raw/{_quote_path(path)}"
        try:
            response = await self._request(api_path, {"ref": ref})
        except GiteaNotFoundError:
            return None
        if max_bytes is not None:
            return await self._read_limited(response, max_bytes)
        return await response.read()

    # ------------------------------------------------------------------
    # Downloads
    # ------------------------------------------------------------------

    async def download_archive(self, owner: str, name: str, ref: str, max_bytes: int) -> bytes:
        """Download the zip archive of a repository at a ref."""
        path = f"/repos/{_quote(owner)}/{_quote(name)}/archive/{_quote(ref)}.zip"
        response = await self._request(path, timeout=DOWNLOAD_TIMEOUT_SECONDS)
        return await self._read_limited(response, max_bytes)

    async def download_release_asset(self, owner: str, name: str, tag: str, filename: str, max_bytes: int) -> bytes:
        """Download a release attachment (hacs.json zip_release).

        The release's attachment list is read through the API, and the file
        is fetched from the attachment's download URL with the token, so
        private repositories work too.
        """
        release = await self._get_object(f"/repos/{_quote(owner)}/{_quote(name)}/releases/tags/{_quote(tag)}")
        download_url = None
        for asset in release.get("assets") or []:
            if asset.get("name") == filename:
                download_url = asset.get("browser_download_url")
                break
        else:
            raise GiteaNotFoundError(f"Release {tag} has no attachment named {filename}")

        if not isinstance(download_url, str) or not download_url:
            raise GiteaResponseError(f"Release attachment {filename} has no download URL")
        return await self._download_url(download_url, max_bytes)

    async def _download_url(self, url: str, max_bytes: int) -> bytes:
        """Download a file served by this Gitea outside /api/v1."""
        # Gitea builds download URLs from its ROOT_URL, which may name a host
        # Home Assistant can't reach. Only the path is used, on the
        # configured base URL, which also keeps the token on this server.
        target = URL(url)
        base = URL(self.base_url)
        base_path = base.path.rstrip("/")
        path = target.path
        if base_path and path.startswith(f"{base_path}/"):
            path = path[len(base_path) :]
        download = f"{self.base_url}{path}"
        # Unlike API requests, attachment downloads follow redirects: a Gitea
        # that keeps attachments in object storage (SERVE_DIRECT) redirects
        # to it. aiohttp drops the Authorization header when a redirect leads
        # to another host, so the token stays on this server.
        try:
            response = await self._session.get(
                download,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT_SECONDS),
            )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise GiteaConnectionError(f"Could not download from {self.base_url}: {type(err).__name__}") from err
        self._raise_for_status(response, path)
        return await self._read_limited(response, max_bytes)

    @staticmethod
    async def _read_limited(response: aiohttp.ClientResponse, max_bytes: int) -> bytes:
        """Read a download, refusing anything larger than max_bytes."""
        length = response.headers.get("Content-Length")
        if length is not None and length.isdigit() and int(length) > max_bytes:
            response.release()
            raise GiteaResponseError("The download is larger than allowed")
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.content.iter_chunked(64 * 1024):
            size += len(chunk)
            if size > max_bytes:
                response.release()
                raise GiteaResponseError("The download is larger than allowed")
            chunks.append(chunk)
        return b"".join(chunks)
