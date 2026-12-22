"""An in-memory Gitea for tests.

FakeGitea has the same methods as GiteaClient and serves repositories built
in the test, so discovery, installer and update tests run without HTTP.
The HTTP side of GiteaClient is tested on its own in test_api.py.
"""

from dataclasses import dataclass, field
import hashlib
import io
import json
from typing import Any
import zipfile

from custom_components.gitea_marketplace.api import (
    GiteaAuthError,
    GiteaNotFoundError,
    GiteaResponseError,
    gitea_file,
)

BASE_URL = "https://gitea.example.com"
INSTANCE = "gitea.example.com"
TOKEN = "secret-token-123"
USERNAME = "homeassistant"


def manifest(domain: str, version: str = "1.0.0", name: str | None = None) -> bytes:
    return json.dumps(
        {
            "domain": domain,
            "name": name or domain.replace("_", " ").title(),
            "version": version,
            "documentation": f"https://example.com/{domain}",
            "codeowners": [],
        }
    ).encode()


def integration_files(domain: str, version: str = "1.0.0", root: str | None = None) -> dict[str, bytes]:
    """Files of a minimal valid integration under custom_components/<domain>."""
    base = f"custom_components/{domain}" if root is None else root
    prefix = f"{base}/" if base else ""
    return {
        f"{prefix}__init__.py": b'"""Test integration."""\n',
        f"{prefix}manifest.json": manifest(domain, version),
        f"{prefix}sensor.py": b"# sensor\n",
    }


def make_zip(files: dict[str, bytes], top: str | None = None, symlinks: dict[str, str] | None = None) -> bytes:
    """Build a zip archive; Gitea source archives have one top-level directory."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, content in files.items():
            name = f"{top}/{path}" if top else path
            archive.writestr(name, content)
        for path, target in (symlinks or {}).items():
            info = zipfile.ZipInfo(f"{top}/{path}" if top else path)
            info.external_attr = 0o120777 << 16
            archive.writestr(info, target)
    return buffer.getvalue()


@dataclass
class FakeRepo:
    owner: str
    name: str
    default_branch: str = "main"
    # ref (branch or tag) -> path -> content
    files: dict[str, dict[str, bytes]] = field(default_factory=dict)
    branches: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    releases: list[dict[str, Any]] = field(default_factory=list)
    assets: dict[tuple[str, str], bytes] = field(default_factory=dict)
    archived: bool = False
    private: bool = True
    # Whether the account owns or collaborates on it (listed by /user/repos).
    member: bool = True
    description: str = "A test repository"
    updated_at: str = "2026-11-01T00:00:00Z"
    # Replaces the archive of a ref, to test broken downloads.
    archive_override: dict[str, bytes] = field(default_factory=dict)

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"

    def as_json(self) -> dict[str, Any]:
        return {
            "id": abs(hash(self.full_name)) % 100000,
            "name": self.name,
            "full_name": self.full_name,
            "owner": {"login": self.owner},
            "html_url": f"{BASE_URL}/{self.full_name}",
            "description": self.description,
            "default_branch": self.default_branch,
            "archived": self.archived,
            "empty": False,
            "private": self.private,
            "updated_at": self.updated_at,
            "permissions": {"admin": False, "push": False, "pull": True},
        }

    def add_release(
        self,
        tag: str,
        files: dict[str, bytes],
        prerelease: bool = False,
        body: str = "",
        draft: bool = False,
    ) -> None:
        self.files[tag] = files
        if tag not in self.tags:
            self.tags.insert(0, tag)
        self.releases.insert(
            0,
            {
                "id": len(self.releases) + 1,
                "tag_name": tag,
                "name": tag,
                "body": body,
                "html_url": f"{BASE_URL}/{self.full_name}/releases/tag/{tag}",
                "published_at": "2026-11-20T00:00:00Z",
                "prerelease": prerelease,
                "draft": draft,
                "assets": [],
            },
        )

    def set_branch(self, branch: str, files: dict[str, bytes], commit: str) -> None:
        self.files[branch] = files
        self.branches[branch] = commit


class FakeGitea:
    """Implements the GiteaClient methods over FakeRepo objects."""

    forge = "Gitea"

    def __init__(self, base_url: str = BASE_URL, token: str = TOKEN) -> None:
        self.base_url = base_url
        self.token = token
        self.valid_token = token
        self.repos: dict[str, FakeRepo] = {}
        self.calls: list[tuple[str, tuple]] = []
        self.fail_with: Exception | None = None

    def file_from_url(self, url: str) -> tuple[str, str, str, str] | None:
        return gitea_file(self.base_url, url)

    def files_url(self, repository_url: str, ref: str, *, is_branch: bool) -> str:
        return f"{repository_url}/src/{'branch' if is_branch else 'tag'}/{ref}/"

    def add(self, repo: FakeRepo) -> FakeRepo:
        self.repos[repo.full_name.lower()] = repo
        return repo

    def _repo(self, owner: str, name: str) -> FakeRepo:
        self._check()
        repo = self.repos.get(f"{owner}/{name}".lower())
        if repo is None:
            raise GiteaNotFoundError(f"Not found: {owner}/{name}")
        return repo

    def _check(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        if self.token != self.valid_token:
            raise GiteaAuthError("Gitea rejected the access token")

    async def get_user(self) -> dict[str, Any]:
        self._check()
        return {"login": USERNAME}

    async def list_repositories(self) -> list[dict[str, Any]]:
        self._check()
        self.calls.append(("list_repositories", ()))
        return [repo.as_json() for repo in self.repos.values() if repo.member]

    async def list_public_repositories(self) -> list[dict[str, Any]]:
        self._check()
        self.calls.append(("list_public_repositories", ()))
        return [repo.as_json() for repo in self.repos.values() if not repo.private]

    async def get_repository(self, owner: str, name: str) -> dict[str, Any]:
        return self._repo(owner, name).as_json()

    async def get_branch(self, owner: str, name: str, branch: str) -> dict[str, Any]:
        self.calls.append(("get_branch", (owner, name, branch)))
        repo = self._repo(owner, name)
        if branch not in repo.branches:
            raise GiteaNotFoundError(f"No branch {branch}")
        return {"name": branch, "commit": {"id": repo.branches[branch]}}

    async def list_tags(self, owner: str, name: str) -> list[dict[str, Any]]:
        self.calls.append(("list_tags", (owner, name)))
        return [{"name": tag} for tag in self._repo(owner, name).tags]

    async def list_releases(self, owner: str, name: str) -> list[dict[str, Any]]:
        self.calls.append(("list_releases", (owner, name)))
        return list(self._repo(owner, name).releases)

    async def list_directory(self, owner: str, name: str, path: str, ref: str) -> list[dict[str, Any]]:
        self.calls.append(("list_directory", (owner, name, path, ref)))
        files = self._repo(owner, name).files.get(ref, {})
        prefix = f"{path}/" if path else ""
        entries: dict[str, tuple[str, str]] = {}
        for file_path, content in files.items():
            if file_path.startswith(prefix):
                rest = file_path[len(prefix) :]
                first = rest.split("/", 1)[0]
                # Like Gitea: a file's sha changes with its content.
                sha = "" if "/" in rest else hashlib.sha1(content).hexdigest()
                entries[first] = ("dir" if "/" in rest else "file", sha)
        return [
            {"name": entry, "path": f"{prefix}{entry}", "type": kind, "sha": sha}
            for entry, (kind, sha) in sorted(entries.items())
        ]

    async def get_file(self, owner: str, name: str, path: str, ref: str, max_bytes: int | None = None) -> bytes | None:
        self.calls.append(("get_file", (owner, name, path, ref)))
        data = self._repo(owner, name).files.get(ref, {}).get(path)
        if data is not None and max_bytes is not None and len(data) > max_bytes:
            raise GiteaResponseError("The download is larger than allowed")
        return data

    async def download_archive(self, owner: str, name: str, ref: str, max_bytes: int) -> bytes:
        repo = self._repo(owner, name)
        self.calls.append(("download_archive", (owner, name, ref)))
        if ref in repo.archive_override:
            return repo.archive_override[ref]
        if ref not in repo.files:
            raise GiteaNotFoundError(f"No ref {ref}")
        return make_zip(repo.files[ref], top=name.lower())

    async def download_release_asset(self, owner: str, name: str, tag: str, filename: str, max_bytes: int) -> bytes:
        repo = self._repo(owner, name)
        self.calls.append(("download_release_asset", (owner, name, tag, filename)))
        if (tag, filename) not in repo.assets:
            raise GiteaNotFoundError(f"No asset {filename}")
        return repo.assets[(tag, filename)]
