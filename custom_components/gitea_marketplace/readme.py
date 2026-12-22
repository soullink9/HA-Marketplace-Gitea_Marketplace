"""The README of a repository and the images in it, for the panel's details page.

Both are read only when someone unfolds the README in the panel, at the
version on offer (the default branch when nothing is on offer), through the
Gitea or GitHub API with the entry's token, so they work for private
repositories too. The panel turns the Markdown into HTML itself
(frontend/lib/readme.js).

An image is handed over only when it is a file of the same repository, as a
data: URL like the icons (see icons.py). The panel keeps an image from
anywhere else, such as a badge, as a link, so opening a README contacts
nobody but the server the repository is on.
"""

import asyncio
import base64
import logging
from typing import TYPE_CHECKING, Any

from .api import GiteaClient, GiteaConnectionError, GiteaError
from .const import MAX_README_BYTES, MAX_README_IMAGE_BYTES, REF_TYPE_BRANCH, REQUEST_TIMEOUT_SECONDS

if TYPE_CHECKING:
    from .manager import IntegrationLocation
    from .models import Repository

_LOGGER = logging.getLogger(__name__)

# README file names in the order they are preferred, compared in lower case.
README_NAMES = ("readme.md", "readme.markdown", "readme", "readme.txt")
# Where Gitea and GitHub look for a README: the root first ("").
README_FOLDERS = ("", ".github", "docs")

# How the image files that browsers show start.
IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)
# An SVG image may have an XML declaration and comments before its <svg> tag.
SVG_SEARCH_BYTES = 4096


def image_type(data: bytes) -> str | None:
    """Return the media type of an image, from its content; None when it is not one the panel shows."""
    for signature, media_type in IMAGE_SIGNATURES:
        if data.startswith(signature):
            return media_type
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    # Safe as a data: URL in an <img>: browsers run no scripts and load
    # nothing from outside in an SVG used that way.
    start = data[:SVG_SEARCH_BYTES].removeprefix(b"\xef\xbb\xbf").lstrip()
    if start.startswith(b"<") and b"<svg" in start:
        return "image/svg+xml"
    return None


def _offered_ref(repository: Repository) -> tuple[str, bool]:
    """The ref the README is read at, and whether that is a branch."""
    if (available := repository.available) is not None:
        return available.ref, available.ref_type == REF_TYPE_BRANCH
    return repository.default_branch, True


async def _find_readme(client: GiteaClient, repository: Repository, ref: str) -> str | None:
    """The path of the README, or None if the repository has none."""
    root = await client.list_directory(repository.owner, repository.name, "", ref)
    folders = {entry.get("name") for entry in root if entry.get("type") == "dir"}
    for folder in README_FOLDERS:
        entries = root
        if folder:
            if folder not in folders:
                continue
            entries = await client.list_directory(repository.owner, repository.name, folder, ref)
        names = {
            entry["name"].lower(): entry["name"]
            for entry in entries
            if isinstance(entry.get("name"), str) and entry.get("type") != "dir"
        }
        for candidate in README_NAMES:
            if candidate in names:
                return f"{folder}/{names[candidate]}" if folder else names[candidate]
    return None


async def async_read_readme(location: IntegrationLocation) -> dict[str, Any] | None:
    """The README of an item's repository, or None if it has none. Raises GiteaError.

    "text" is its Markdown, "path" where it is in the repository, and
    "files_url" the web address of the repository's files at that version,
    which the panel completes relative links with.
    """
    client = location.coordinator.client
    repository = location.repository
    ref, is_branch = _offered_ref(repository)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            path = await _find_readme(client, repository, ref)
            if path is None:
                return None
            data = await client.get_file(repository.owner, repository.name, path, ref, max_bytes=MAX_README_BYTES)
    except TimeoutError as err:
        raise GiteaConnectionError(f"{client.forge} at {client.base_url} does not answer") from err
    if data is None:
        return None
    return {
        "text": data.decode("utf-8-sig", errors="replace"),
        "path": path,
        "files_url": client.files_url(repository.url, ref, is_branch=is_branch),
    }


def repository_image(client: GiteaClient, repository: Repository, source: str) -> tuple[str, str] | None:
    """Return (path, ref) of a README image that is a file of this repository, else None.

    source is a path from the repository's root ("/docs/panel.png", which the
    panel makes of a relative address), or a full link to a file of the
    repository on its own server.
    """
    if source.startswith("/"):
        path, ref = source[1:], _offered_ref(repository)[0]
    else:
        try:
            file = client.file_from_url(source)
        except ValueError:
            return None  # not an address at all
        if file is None:
            return None
        owner, name, ref, path = file
        if f"{owner}/{name}".lower() != repository.full_name.lower():
            return None
    # A README is third-party text: ".." could otherwise lead the request,
    # which carries the token, to another API address of the server.
    if any(part in ("", ".", "..") for part in path.split("/")):
        return None
    return path, ref


async def async_read_image(location: IntegrationLocation, source: str) -> str | None:
    """A README image as a data: URL, or None when it is not an image in this repository that can be shown."""
    client = location.coordinator.client
    repository = location.repository
    if (found := repository_image(client, repository, source)) is None:
        return None
    path, ref = found
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            data = await client.get_file(repository.owner, repository.name, path, ref, max_bytes=MAX_README_IMAGE_BYTES)
    except (GiteaError, TimeoutError) as err:
        _LOGGER.debug("Could not read the README image %s of %s: %s", path, repository.full_name, err)
        return None
    if data is None or (media_type := image_type(data)) is None:
        return None
    return f"data:{media_type};base64,{base64.b64encode(data).decode('ascii')}"
