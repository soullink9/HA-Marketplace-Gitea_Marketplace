"""Asynchronous client for the GitHub REST API.

GitHubClient is GiteaClient (api.py) for GitHub: the rest of Gitea
Marketplace talks to both the same way, so integrations and blueprints in
private GitHub repositories work exactly like those on a Gitea server.
Only what differs between the two APIs is changed here:

  - the address (api.github.com) and the headers GitHub asks for;
  - pages are sized with per_page instead of limit;
  - there is no list of every public repository: GitHub has millions, so
    discovery covers the repositories the token can read;
  - a branch names its commit "sha" instead of "id";
  - a raw file is read from /contents with the raw media type;
  - source archives (/zipball) and release attachments are served from
    other GitHub hosts through a redirect, which is followed for downloads
    only. aiohttp drops the Authorization header on a redirect to another
    host, so the token stays with api.github.com; GitHub signs the link it
    redirects to instead.

As with Gitea, the token is sent only in the Authorization header and never
appears in a URL, a log line or an error message.
"""

from typing import Any

import aiohttp
from yarl import URL

from .api import (
    GiteaClient,
    GiteaConnectionError,
    GiteaNotFoundError,
    GiteaRateLimitError,
    GiteaResponseError,
    _quote,
    _quote_path,
)
from .const import DOWNLOAD_TIMEOUT_SECONDS

GITHUB_URL = "https://github.com"
GITHUB_API_URL = "https://api.github.com"
# The host GitHub serves raw files from, as in links people share.
GITHUB_RAW_HOST = "raw.githubusercontent.com"
# The REST API version this client is written against.
GITHUB_API_VERSION = "2022-11-28"

# Media types: JSON (the default), a file's raw content, and a release
# attachment's bytes.
JSON_TYPE = "application/vnd.github+json"
RAW_TYPE = "application/vnd.github.raw"
BINARY_TYPE = "application/octet-stream"


def github_file(url: str) -> tuple[str, str, str, str] | None:
    """Split a link to a file on GitHub into (owner, repository, ref, path).

    Understands the links GitHub shows for a file:
      https://github.com/<owner>/<repo>/blob/<ref>/<path>
      https://github.com/<owner>/<repo>/raw/<ref>/<path>
      https://raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>
      https://raw.githubusercontent.com/<owner>/<repo>/refs/heads/<ref>/<path>
    The ref is one path segment, as in Home Assistant's own blueprint
    importer. Returns None for anything else.
    """
    link = URL(url)
    if link.scheme != "https":
        return None
    parts = [part for part in link.path.split("/") if part]
    if link.host == "github.com":
        # owner, repo, blob|raw, ref, path...
        if len(parts) < 5 or parts[2] not in ("blob", "raw"):
            return None
        return parts[0], parts[1], parts[3], "/".join(parts[4:])
    if link.host == GITHUB_RAW_HOST:
        if len(parts) >= 6 and parts[2] == "refs" and parts[3] in ("heads", "tags"):
            return parts[0], parts[1], parts[4], "/".join(parts[5:])
        # owner, repo, ref, path...
        if len(parts) < 4:
            return None
        return parts[0], parts[1], parts[2], "/".join(parts[3:])
    return None


class GitHubClient(GiteaClient):
    """Talks to GitHub with one access token, the way GiteaClient talks to Gitea."""

    forge = "GitHub"
    page_size_parameter = "per_page"

    def __init__(self, session: aiohttp.ClientSession, token: str | None) -> None:
        """Set up the client for github.com.

        Without a token it reads public repositories only, as anyone may
        (GitHub allows 60 such requests an hour); used to look for more
        blueprints in the repository of one followed from a public GitHub link.
        """
        super().__init__(session, GITHUB_URL, token or "")
        self._api_url = GITHUB_API_URL

    @property
    def _headers(self) -> dict[str, str]:
        headers = {"Accept": JSON_TYPE, "X-GitHub-Api-Version": GITHUB_API_VERSION}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def file_from_url(self, url: str) -> tuple[str, str, str, str] | None:
        """Split a GitHub file link into (owner, repository, ref, path); see github_file."""
        return github_file(url)

    def files_url(self, repository_url: str, ref: str, *, is_branch: bool) -> str:
        """The web address of a repository's files at a ref, ending in a slash (GitHub's is the same for any ref)."""
        return f"{repository_url}/blob/{_quote_path(ref)}/"

    def _raise_for_status(self, response: aiohttp.ClientResponse, path: str) -> None:
        """As for Gitea, but GitHub reports a used-up rate limit as HTTP 403."""
        if response.status in (403, 429) and response.headers.get("X-RateLimit-Remaining") == "0":
            response.release()
            raise GiteaRateLimitError("GitHub's rate limit for this token is used up; try again later")
        super()._raise_for_status(response, path)

    # ------------------------------------------------------------------
    # What GitHub does differently
    # ------------------------------------------------------------------

    async def list_public_repositories(self) -> list[dict[str, Any]]:
        """Return nothing: GitHub can't list every public repository.

        Public repositories of other accounts are added by hand instead.
        """
        return []

    async def get_branch(self, owner: str, name: str, branch: str) -> dict[str, Any]:
        """Return a branch, with its commit's sha also under "id" as Gitea names it."""
        data = await super().get_branch(owner, name, branch)
        commit = data.get("commit")
        if isinstance(commit, dict) and "id" not in commit:
            commit["id"] = commit.get("sha")
        return data

    async def get_file(self, owner: str, name: str, path: str, ref: str, max_bytes: int | None = None) -> bytes | None:
        """Return a file's raw content at a ref, or None if it doesn't exist."""
        api_path = f"/repos/{_quote(owner)}/{_quote(name)}/contents/{_quote_path(path)}"
        try:
            body, _total = await self._get_validated(api_path, {"ref": ref}, accept=RAW_TYPE, max_bytes=max_bytes)
        except GiteaNotFoundError:
            return None
        return body

    async def download_archive(self, owner: str, name: str, ref: str, max_bytes: int) -> bytes:
        """Download the zip archive of a repository at a ref.

        GitHub's archive has one top-level directory (<owner>-<repo>-<sha>/),
        which the installer finds as it does Gitea's.
        """
        url = f"{GITHUB_API_URL}/repos/{_quote(owner)}/{_quote(name)}/zipball/{_quote(ref)}"
        return await self._download(url, JSON_TYPE, max_bytes)

    async def download_release_asset(self, owner: str, name: str, tag: str, filename: str, max_bytes: int) -> bytes:
        """Download a release attachment (hacs.json zip_release) through the API.

        The attachment's API address with the binary media type works for
        private repositories; its browser download link does not.
        """
        release = await self._get_object(f"/repos/{_quote(owner)}/{_quote(name)}/releases/tags/{_quote(tag)}")
        for asset in release.get("assets") or []:
            if asset.get("name") == filename:
                url = asset.get("url")
                break
        else:
            raise GiteaNotFoundError(f"Release {tag} has no attachment named {filename}")
        if not isinstance(url, str) or not url.startswith(f"{GITHUB_API_URL}/"):
            raise GiteaResponseError(f"Release attachment {filename} has no API address")
        return await self._download(url, BINARY_TYPE, max_bytes)

    async def _download(self, url: str, accept: str, max_bytes: int) -> bytes:
        """Download from the API, following GitHub's redirect to its download host."""
        try:
            response = await self._session.get(
                url,
                headers={**self._headers, "Accept": accept},
                timeout=aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT_SECONDS),
            )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise GiteaConnectionError(f"Could not download from GitHub: {type(err).__name__}") from err
        self._raise_for_status(response, URL(url).path)
        return await self._read_limited(response, max_bytes)
