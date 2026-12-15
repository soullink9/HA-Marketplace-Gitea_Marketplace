"""Data models: repositories, integrations, releases and install records.

These are plain dataclasses with no Home Assistant or network code, so the
discovery, installer and frontend code can share them and tests can build
them by hand.
"""

from dataclasses import asdict, dataclass, field
from typing import Any

from .const import REF_TYPE_BRANCH, SOURCE


def repository_id(instance: str, full_name: str) -> str:
    """Return the unique id of a repository: its Gitea instance plus owner/name.

    For example "gitea.example.com/owner/repository". Lowercase, because
    Gitea treats owner and repository names case-insensitively.
    """
    return f"{instance}/{full_name}".lower()


def integration_id(repo_id: str, domain: str) -> str:
    """Return the unique id of one integration inside a repository."""
    return f"{repo_id}#{domain}"


@dataclass(slots=True)
class Release:
    """A Gitea release, or a plain tag shown as a version."""

    tag: str
    version: str
    name: str
    body: str
    url: str | None
    published_at: str | None
    prerelease: bool = False
    # False for a tag without a release: tags can be installed but are not
    # treated as published releases (the Marketplace convention).
    is_release: bool = True
    # How often its attachments were downloaded, as Gitea or GitHub count
    # it; None when it has no attachments (source archives aren't counted).
    downloads: int | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict, for the panel and diagnostics."""
        return asdict(self)


@dataclass(slots=True)
class HacsManifest:
    """The hacs.json keys that matter for installing an integration."""

    name: str | None = None
    content_in_root: bool = False
    zip_release: bool = False
    filename: str | None = None
    hide_default_branch: bool = False
    homeassistant: str | None = None
    persistent_directory: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict, for the panel and diagnostics."""
        return asdict(self)


@dataclass(slots=True)
class AvailableRef:
    """What an integration would be installed from right now."""

    ref: str
    ref_type: str
    version: str

    @property
    def is_development(self) -> bool:
        """Branch installs are development versions."""
        return self.ref_type == REF_TYPE_BRANCH


@dataclass(slots=True)
class Integration:
    """One integration found in a repository (custom_components/<domain>)."""

    domain: str
    name: str
    manifest_version: str
    # Path of the integration directory inside the repository; "" when the
    # repository uses content_in_root.
    path: str
    documentation: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict, for the panel and diagnostics."""
        return asdict(self)


@dataclass(slots=True)
class Repository:
    """A Gitea repository that contains one or more integrations."""

    id: str
    instance: str
    entry_id: str
    owner: str
    name: str
    url: str
    description: str
    default_branch: str
    default_branch_commit: str | None
    updated_at: str | None
    hacs: HacsManifest
    integrations: list[Integration]
    releases: list[Release] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    available: AvailableRef | None = None
    # The branch or tag the person chose for a manually added repository.
    ref_preference: str | None = None
    manual: bool = False

    @property
    def full_name(self) -> str:
        """The repository's owner/name."""
        return f"{self.owner}/{self.name}"

    @property
    def display_name(self) -> str:
        """The name shown to people: hacs.json's name, else the repository name."""
        return self.hacs.name or self.name

    @property
    def latest_release(self) -> Release | None:
        """The release the available version comes from, if any."""
        if self.available is None:
            return None
        for release in self.releases:
            if release.tag == self.available.ref:
                return release
        return None


@dataclass(slots=True)
class InstallRecord:
    """What Gitea Marketplace installed, kept in Home Assistant storage.

    This, not manifest.json, is what decides whether an integration is
    managed by Gitea Marketplace.
    """

    domain: str
    repository: str
    repository_id: str
    instance: str
    installed_version: str
    installed_ref: str
    ref_type: str
    installed_at: str
    installed_commit: str | None = None
    source: str = SOURCE

    @property
    def is_development(self) -> bool:
        """Whether this was installed from a branch rather than a release or tag."""
        return self.ref_type == REF_TYPE_BRANCH

    def as_dict(self) -> dict[str, Any]:
        """Return the record as stored."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InstallRecord:
        """Read a stored record."""
        known = {name: data[name] for name in cls.__dataclass_fields__ if name in data}
        return cls(**known)
