"""Create or update a release on Gitea and upload (replace) its files.

Usage: publish_gitea_release.py <tag> <commit> <title> <notes.md> <files...>

Environment:
  GITEA_API_URL      the API base, e.g. https://gitea.example/api/v1 (or the
                     runner's internal address)
  GITEA_REPOSITORY   owner/repository
  GITEA_TOKEN        a token that may create releases

Running it again for the same tag updates the title and notes and replaces
the files, so a failed or partial run can simply be repeated. The token goes
only into the Authorization header and is never printed.

Standard library only; used by the Gitea release workflow.
"""

import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

from project import is_release_tag

TIMEOUT_SECONDS = 120


class GiteaApi:
    """The few Gitea release API calls this script needs."""

    def __init__(self, api_url: str, repository: str, token: str) -> None:
        """Remember where the repository's API is and how to sign in."""
        self.base = f"{api_url.rstrip('/')}/repos/{repository}"
        self.headers = {"Authorization": f"token {token}", "Accept": "application/json"}

    def call(self, method: str, path: str, body: bytes | None = None, content_type: str | None = None):
        """Send one request; return (HTTP status, decoded JSON or None)."""
        headers = dict(self.headers)
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(f"{self.base}{path}", data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                data = response.read()
                return response.status, json.loads(data) if data else None
        except urllib.error.HTTPError as err:
            return err.code, None

    def json_call(self, method: str, path: str, payload: dict):
        """Send a JSON body."""
        return self.call(method, path, json.dumps(payload).encode(), "application/json")


def multipart(path: Path) -> tuple[bytes, str]:
    """Encode one file as multipart/form-data, the way Gitea takes release attachments."""
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="attachment"; filename="{path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + path.read_bytes() + tail, f"multipart/form-data; boundary={boundary}"


def publish(api: GiteaApi, tag: str, commit: str, title: str, notes: str, files: list[Path]) -> None:
    """Create or update the release, then replace its files. Raises RuntimeError on failure."""
    payload = {
        "tag_name": tag,
        "target_commitish": commit,
        "name": title,
        "body": notes,
        "draft": False,
        "prerelease": False,
    }
    status, release = api.call("GET", f"/releases/tags/{urllib.parse.quote(tag, safe='')}")
    if status == 404:
        status, release = api.json_call("POST", "/releases", payload)
        if status != 201 or not release:
            raise RuntimeError(f"Creating release {tag} failed with HTTP {status}")
        print(f"Created release {tag}")
    elif status == 200 and release:
        status, release = api.json_call("PATCH", f"/releases/{release['id']}", payload)
        if status != 200 or not release:
            raise RuntimeError(f"Updating release {tag} failed with HTTP {status}")
        print(f"Updated release {tag}")
    else:
        raise RuntimeError(f"Looking up release {tag} failed with HTTP {status}")

    existing = {asset["name"]: asset["id"] for asset in release.get("assets") or []}
    for path in files:
        if path.name in existing:
            status, _ = api.call("DELETE", f"/releases/{release['id']}/assets/{existing[path.name]}")
            if status != 204:
                raise RuntimeError(f"Removing the old {path.name} failed with HTTP {status}")
        body, content_type = multipart(path)
        name = urllib.parse.quote(path.name)
        status, _ = api.call("POST", f"/releases/{release['id']}/assets?name={name}", body, content_type)
        if status != 201:
            raise RuntimeError(f"Uploading {path.name} failed with HTTP {status}")
        print(f"Uploaded {path.name}")


def main(argv: list[str]) -> int:
    """Check the arguments and publish."""
    if len(argv) < 5:
        print(__doc__, file=sys.stderr)
        return 2
    tag, commit, title, notes_file, *names = argv
    if not is_release_tag(tag):
        print(f"::error::{tag!r} is not a release tag", file=sys.stderr)
        return 1
    files = [Path(name) for name in names]
    for path in files:
        if not path.is_file():
            print(f"::error::{path} doesn't exist", file=sys.stderr)
            return 1
    api = GiteaApi(os.environ["GITEA_API_URL"], os.environ["GITEA_REPOSITORY"], os.environ["GITEA_TOKEN"])
    try:
        publish(api, tag, commit, title, Path(notes_file).read_text(encoding="utf-8"), files)
    except RuntimeError as err:
        print(f"::error::{err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
