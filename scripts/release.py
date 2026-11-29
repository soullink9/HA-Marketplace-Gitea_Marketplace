"""Create the release for the current version, if it doesn't exist yet.

Used by both workflows: on Gitea (FORGE=gitea) and on the GitHub copy
(FORGE=github). Reads the version from manifest.json (see version.py).
When release v<version> doesn't exist, it is created for the current commit
(reusing tag v<version> if it was pushed already), with the CHANGELOG
section as its description, and dist/gitea_marketplace.zip is attached.
When it exists, nothing happens, so a release never changes afterwards.

Environment:
  FORGE         "gitea" or "github"
  API_URL       API base: https://gitea.example.com/api/v1 or https://api.github.com
  REPOSITORY    owner/repository
  TOKEN         token that may create releases
  SHA           the commit to release
  PUBLIC_URL    optional: public (GitHub) repository URL for links in notes

Standard library only.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import version as version_script  # noqa: E402  (scripts/ is not a package)

ROOT = Path(__file__).resolve().parent.parent
ASSET = ROOT / "dist" / "gitea_marketplace.zip"


def request(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None = None,
    content_type: str | None = None,
):
    """Send a request; return (HTTP status, decoded JSON or None)."""
    all_headers = dict(headers)
    if content_type:
        all_headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, method=method, headers=all_headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            data = response.read()
            return response.status, json.loads(data) if data else None
    except urllib.error.HTTPError as err:
        return err.code, None


def multipart(field: str, filename: str, content: bytes) -> tuple[bytes, str]:
    """Encode one file as multipart/form-data (how Gitea takes attachments)."""
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + content + tail, f"multipart/form-data; boundary={boundary}"


def auth_headers(forge: str, token: str) -> dict[str, str]:
    if forge == "github":
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
    return {"Authorization": f"token {token}", "Accept": "application/json"}


def upload_asset(forge: str, api: str, repo: str, release: dict, headers: dict[str, str]) -> int:
    """Attach the zip to the release; return the HTTP status."""
    content = ASSET.read_bytes()
    name = urllib.parse.quote(ASSET.name)
    if forge == "github":
        # GitHub takes the raw file on its upload host, given in the release
        # as a URL template ending in {?name,label}.
        upload_url = release["upload_url"].split("{", 1)[0]
        status, _ = request("POST", f"{upload_url}?name={name}", headers, content, "application/zip")
        return status
    body, content_type = multipart("attachment", ASSET.name, content)
    url = f"{api}/repos/{repo}/releases/{release['id']}/assets?name={name}"
    status, _ = request("POST", url, headers, body, content_type)
    return status


def main() -> int:
    forge = os.environ["FORGE"]
    if forge not in ("gitea", "github"):
        print(f"FORGE must be gitea or github, not {forge!r}", file=sys.stderr)
        return 1
    api = os.environ["API_URL"].rstrip("/")
    repo = os.environ["REPOSITORY"]
    sha = os.environ["SHA"]
    public_url = os.environ.get("PUBLIC_URL", "").rstrip("/")
    headers = auth_headers(forge, os.environ["TOKEN"])

    version = version_script.read_version()
    notes = version_script.changelog_section(version)
    if notes is None:
        print(f"CHANGELOG.md has no section for {version}", file=sys.stderr)
        return 1
    tag = f"v{version}"
    base = f"{api}/repos/{repo}"

    status, _ = request("GET", f"{base}/releases/tags/{urllib.parse.quote(tag)}", headers)
    if status == 200:
        print(f"{tag} is already released; nothing to do.")
        return 0
    if status != 404:
        print(f"{forge} answered HTTP {status} when looking up {tag}", file=sys.stderr)
        return 1

    if public_url:
        notes += f"\n\nDocumentation: {public_url}#documentation"
    payload = json.dumps(
        {"tag_name": tag, "target_commitish": sha, "name": tag, "body": notes}
    ).encode()
    status, release = request("POST", f"{base}/releases", headers, payload, "application/json")
    if status != 201 or not release:
        print(f"Creating release {tag} failed with HTTP {status}", file=sys.stderr)
        return 1

    status = upload_asset(forge, api, repo, release, headers)
    if status != 201:
        print(f"Attaching {ASSET.name} failed with HTTP {status}", file=sys.stderr)
        return 1

    print(f"Released {tag} on {forge} with {ASSET.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
