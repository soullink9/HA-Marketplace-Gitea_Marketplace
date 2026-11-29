"""Create the Gitea release for the current version, if it doesn't exist yet.

Reads the version from manifest.json (see version.py). When release
v<version> doesn't exist on Gitea, it is created for the current commit
(reusing tag v<version> if it was pushed already), with the CHANGELOG
section as its description, and dist/gitea_marketplace.zip is attached.
When it exists, nothing happens, so a release never changes afterwards.

Environment:
  GITEA_API     Gitea API base, e.g. https://gitea.example.com/api/v1
  GITEA_REPO    owner/repository
  GITEA_TOKEN   token that may create releases (write:repository)
  GITEA_SHA     the commit to release
  PUBLIC_URL    optional: public (GitHub) repository URL for links in notes

Standard library only; used by the Gitea workflow.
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


def request(method: str, url: str, token: str, body: bytes | None = None, content_type: str | None = None):
    headers = {"Authorization": f"token {token}", "Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            data = response.read()
            return response.status, json.loads(data) if data else None
    except urllib.error.HTTPError as err:
        return err.code, None


def multipart(field: str, filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + content + tail, f"multipart/form-data; boundary={boundary}"


def main() -> int:
    api = os.environ["GITEA_API"].rstrip("/")
    repo = os.environ["GITEA_REPO"]
    token = os.environ["GITEA_TOKEN"]
    sha = os.environ["GITEA_SHA"]
    public_url = os.environ.get("PUBLIC_URL", "").rstrip("/")

    version = version_script.read_version()
    notes = version_script.changelog_section(version)
    if notes is None:
        print(f"CHANGELOG.md has no section for {version}", file=sys.stderr)
        return 1
    tag = f"v{version}"
    base = f"{api}/repos/{repo}"

    status, _ = request("GET", f"{base}/releases/tags/{urllib.parse.quote(tag)}", token)
    if status == 200:
        print(f"{tag} is already released; nothing to do.")
        return 0
    if status != 404:
        print(f"Gitea answered HTTP {status} when looking up {tag}", file=sys.stderr)
        return 1

    if public_url:
        notes += f"\n\nDocumentation: {public_url}#documentation"
    payload = json.dumps(
        {"tag_name": tag, "target_commitish": sha, "name": tag, "body": notes}
    ).encode()
    status, release = request("POST", f"{base}/releases", token, payload, "application/json")
    if status != 201 or not release:
        print(f"Creating release {tag} failed with HTTP {status}", file=sys.stderr)
        return 1

    body, content_type = multipart("attachment", ASSET.name, ASSET.read_bytes())
    url = f"{base}/releases/{release['id']}/assets?name={urllib.parse.quote(ASSET.name)}"
    status, _ = request("POST", url, token, body, content_type)
    if status != 201:
        print(f"Attaching {ASSET.name} failed with HTTP {status}", file=sys.stderr)
        return 1

    print(f"Released {tag} with {ASSET.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
