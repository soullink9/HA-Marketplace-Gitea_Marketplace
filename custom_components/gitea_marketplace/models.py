"""Data models: repositories, integrations, cards, themes, releases and install records.

These are plain dataclasses with no Home Assistant or network code, so the
discovery, installer and frontend code can share them and tests can build
them by hand.

An integration, a dashboard card and a theme are all an `Integration` with a
`kind`. Each has a key that is unique across kinds: the domain for an
integration, "card:<folder>" or "theme:<folder>" otherwise (see item_key).
The install records, the update entities and the panel use that key where
integrations use their domain, so all three share the same machinery.
"""

from dataclasses import asdict, dataclass, field
from typing import Any

from .const import KIND_INTEGRATION, KINDS, REF_TYPE_BRANCH, SOURCE


def repository_id(instance: str, full_name: str) -> str:
    """Return the unique id of a repository: its Gitea instance plus owner/name.

    For example "gitea.example.com/owner/repository". Lowercase, because
    Gitea treats owner and repository names case-insensitively.
    """
    return f"{instance}/{full_name}".lower()


def integration_id(repo_id: str, domain: str) -> str:
    """Return the unique id of one integration inside a repository."""
    return f"{repo_id}#{domain}"


def item_key(kind: str, folder: str) -> str:
    """Return the key of an installable item: the domain of an integration, "<kind>:<folder>" otherwise."""
    return folder if kind == KIND_INTEGRATION else f"{kind}:{folder}"


def split_item_key(key: str) -> tuple[str, str]:
    """Return (kind, folder) of an item key; a key without a known kind is an integration domain."""
    kind, separator, folder = key.partition(":")
    if separator and kind in KINDS and kind != KIND_INTEGRATION:
        return kind, folder
    return KIND_INTEGRATION, key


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
    # The names of its attachments (a dashboard card can ship as one).
    assets: list[str] = field(default_factory=list)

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
    """One installable item found in a repository.

    An integration (custom_components/<domain>), a dashboard card or a
    theme, told apart by kind. For a card or a theme, domain holds its key
    ("card:<folder>", "theme:<folder>", see item_key) and manifest_version
    is empty.
    """

    domain: str
    name: str
    manifest_version: str
    # Integration: path of its directory inside the repository; "" when the
    # repository uses content_in_root. Card: where its file is, "" (the
    # root), "dist" or "release" (an attachment of the release). Theme: the
    # directory of its YAML files, "themes" or "" (content_in_root).
    path: str
    documentation: str | None = None
    kind: str = KIND_INTEGRATION
    # Card: the JavaScript module loaded as the dashboard resource. Theme:
    # the main YAML file. None for an integration.
    filename: str | None = None

    @property
    def folder(self) -> str:
        """The directory it is installed to: the domain, or the card's or theme's folder."""
        return split_item_key(self.domain)[1]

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
    updated_at: str | None
    hacs: HacsManifest
    integrations: list[Integration]
    releases: list[Release] = field(default_factory=list)
    # None until something needs them: a sync reads the releases only (see
    # GiteaMarketplaceCoordinator.async_load_tags).
    tags: list[str] | None = None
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
    kind: str = KIND_INTEGRATION
    # Card: the module registered as dashboard resource (see dashboard.py).
    filename: str | None = None
    # Theme: the names of the themes its files hold.
    themes: list[str] | None = None
    # The version that was installed before the last update, kept in the
    # backup folder named here (inside .gitea_marketplace/backups), so the
    # update can be rolled back. None when there is nothing to go back to.
    previous_version: str | None = None
    previous_ref: str | None = None
    previous_ref_type: str | None = None
    previous_commit: str | None = None
    backup: str | None = None

    @property
    def is_development(self) -> bool:
        """Whether this was installed from a branch rather than a release or tag."""
        return self.ref_type == REF_TYPE_BRANCH

    @property
    def can_roll_back(self) -> bool:
        """Whether a previous version is recorded to go back to (its backup is checked on disk)."""
        return bool(self.previous_version and self.previous_ref and self.previous_ref_type and self.backup)

    def as_dict(self) -> dict[str, Any]:
        """Return the record as stored."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InstallRecord:
        """Read a stored record."""
        known = {name: data[name] for name in cls.__dataclass_fields__ if name in data}
        return cls(**known)
