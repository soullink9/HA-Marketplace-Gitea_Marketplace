"""Constants and configuration keys for Gitea Marketplace."""

from datetime import timedelta
import re
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "gitea_marketplace"
NAME: Final = "Gitea Marketplace"

# The "source" written into every install record, so an installation can be
# told apart from one made by hand or by another manager.
SOURCE: Final = DOMAIN

# Config entry data (set up once, in the config flow).
CONF_URL: Final = "url"
CONF_USERNAME: Final = "username"
CONF_TOKEN: Final = "token"
CONF_VERIFY_SSL: Final = "verify_ssl"
# Which kind of server the entry is: a Gitea server or GitHub. Entries made
# before GitHub was supported have no forge and are Gitea servers.
CONF_FORGE: Final = "forge"
FORGE_GITEA: Final = "gitea"
FORGE_GITHUB: Final = "github"
# The instance name of repositories on GitHub (the host of their address).
GITHUB_INSTANCE: Final = "github.com"

# Config entry options (changeable later, in the options flow or the panel).
CONF_UPDATE_INTERVAL: Final = "update_interval"
CONF_DISCOVERY: Final = "discovery"
CONF_INCLUDE_PRERELEASES: Final = "include_prereleases"
CONF_INCLUDE_PUBLIC_REPOSITORIES: Final = "include_public_repositories"
CONF_TRACK_BLUEPRINTS: Final = "track_blueprints"
CONF_REPOSITORIES: Final = "repositories"

# Keys of one manually added repository in CONF_REPOSITORIES.
CONF_OWNER: Final = "owner"
CONF_NAME: Final = "name"
CONF_REF: Final = "ref"

# The update interval is set in hours; 24 hours is the default.
DEFAULT_UPDATE_INTERVAL_HOURS: Final = 24
MIN_UPDATE_INTERVAL_HOURS: Final = 1
MAX_UPDATE_INTERVAL_HOURS: Final = 168
DEFAULT_DISCOVERY: Final = True
DEFAULT_INCLUDE_PRERELEASES: Final = False
# Public repositories of every account on the server are part of discovery
# unless this is ticked off.
DEFAULT_INCLUDE_PUBLIC_REPOSITORIES: Final = True
DEFAULT_VERIFY_SSL: Final = True
# Saved blueprints with a source_url are checked for updates unless this is
# ticked off (see blueprints.py).
DEFAULT_TRACK_BLUEPRINTS: Final = True

# Storage of the install records (see storage.py).
STORAGE_KEY: Final = f"{DOMAIN}.installed"
STORAGE_VERSION: Final = 1

# Gitea Marketplace's own working directory inside the configuration
# directory. Staging and backups live here, on the same file system as
# custom_components, so directories can be swapped with an atomic rename.
WORK_DIRECTORY: Final = f".{DOMAIN}"
STAGING_DIRECTORY: Final = "staging"
BACKUP_DIRECTORY: Final = "backups"
# Inside BACKUP_DIRECTORY: the copy of a blueprint kept while it is updated.
BLUEPRINT_BACKUP_DIRECTORY: Final = "blueprints"

CUSTOM_COMPONENTS: Final = "custom_components"

# What a repository can hold. Integrations go to custom_components/<domain>;
# dashboard cards (the Home Assistant Marketplace's "plugin" category) to
# CARDS_DIRECTORY/<folder>, served at CARDS_URL and added as a dashboard
# resource; themes to THEMES_DIRECTORY/<folder>, read by the frontend's
# `themes: !include_dir_merge_named themes`.
KIND_INTEGRATION: Final = "integration"
KIND_CARD: Final = "card"
KIND_THEME: Final = "theme"
KINDS: Final = (KIND_INTEGRATION, KIND_CARD, KIND_THEME)
CARDS_DIRECTORY: Final = "www/gitea_marketplace"
CARDS_URL: Final = f"/{DOMAIN}_files"
THEMES_DIRECTORY: Final = "themes"
# A card's files sit in the repository root or in dist/, or come as a
# release attachment (the file itself, or a ZIP of the same name).
CARD_DIST_DIRECTORY: Final = "dist"
CARD_CONTENT_RELEASE: Final = "release"
# The Home Assistant Marketplace's list of its repositories, read (never
# written) to tell which integrations it manages (see ha_marketplace.py).
HA_MARKETPLACE_STORAGE_FILE: Final = ".storage/marketplace.repositories"
# The same list as the community integration the Home Assistant Marketplace
# replaced wrote it, read only until Home Assistant has adopted it.
LEGACY_MARKETPLACE_STORAGE_FILE: Final = ".storage/hacs.repositories"

# Brand icons: <integration>/brand/icon.png, a PNG of at most this size.
BRAND_ICON_PATH: Final = "brand/icon.png"
# Where a card's or theme's repository can keep its icon, in the order tried.
REPOSITORY_ICON_PATHS: Final = ("icon.png", BRAND_ICON_PATH)
MAX_ICON_BYTES: Final = 512 * 1024
# The README on the details page and each image in it (readme.py). A larger
# README is refused; a larger image stays a link.
MAX_README_BYTES: Final = 512 * 1024
MAX_README_IMAGE_BYTES: Final = 5 * 1024 * 1024
# Pictures of the update entities, shown in Settings > Updates (icons.py).
# An integration shows its own brand icon, or the integration picture when it
# has none; a blueprint shows the blueprint picture. Both pictures ship in
# images/. A card or theme shows its repository's icon, or Gitea
# Marketplace's own.
PICTURE_URL: Final = f"/api/{DOMAIN}/picture"
IMAGES_DIRECTORY: Final = "images"
INTEGRATION_PICTURE: Final = "integration.png"
BLUEPRINT_PICTURE: Final = "blueprint.png"
MANIFEST_JSON: Final = "manifest.json"
HACS_JSON: Final = "hacs.json"

# A Home Assistant integration domain: lowercase letters, digits and single
# underscores, not starting or ending with an underscore. This matches the
# rule Home Assistant applies to its own domains.
DOMAIN_PATTERN: Final = re.compile(r"^(?!_)(?!.*__)[a-z0-9_]+(?<!_)$")

# Limits on downloaded archives, so a broken or hostile archive can't fill
# the disk (a "zip bomb").
MAX_ARCHIVE_BYTES: Final = 100 * 1024 * 1024
MAX_EXTRACTED_BYTES: Final = 250 * 1024 * 1024
MAX_ARCHIVE_ENTRIES: Final = 10_000

# Gitea API paging. 50 is the default maximum page size of a Gitea server.
PAGE_SIZE: Final = 50
MAX_PAGES: Final = 100

# Retries for rate limits and temporary network failures.
MAX_RETRIES: Final = 3
MAX_RETRY_WAIT_SECONDS: Final = 60
REQUEST_TIMEOUT_SECONDS: Final = 30
# How long someone waiting in the panel waits for a server that sends
# nothing at all: during "Check for updates" and when details are opened.
SILENT_SERVER_SECONDS: Final = 10
DOWNLOAD_TIMEOUT_SECONDS: Final = 300
# Home Assistant allows 10 seconds for an import from the UI; a scheduled
# check can wait a little longer.
BLUEPRINT_FETCH_TIMEOUT_SECONDS: Final = 30
# How long the panel's "Check for updates" waits for the check before it
# answers with what is known so far and its progress (the check goes on in
# the background and the panel asks again).
CHECK_FOR_UPDATES_WAIT_SECONDS: Final = 3

# Kinds of ref an integration can be installed from.
REF_TYPE_RELEASE: Final = "release"
REF_TYPE_TAG: Final = "tag"
REF_TYPE_BRANCH: Final = "branch"

# Frontend panel.
PANEL_URL_PATH: Final = DOMAIN.replace("_", "-")
PANEL_TITLE: Final = NAME
PANEL_ICON: Final = "mdi:store"
PANEL_COMPONENT: Final = "gitea-marketplace-panel"
STATIC_URL: Final = f"/{DOMAIN}_static"
# Gitea Marketplace's own brand icon, shown in the panel's top bar.
BRAND_URL: Final = f"/{DOMAIN}_brand"

# Signal sent when the install records change, so entities can follow.
SIGNAL_INSTALLED_CHANGED: Final = f"{DOMAIN}_installed_changed"

PLATFORMS: Final = [Platform.SENSOR, Platform.UPDATE]


def update_interval(hours: int) -> timedelta:
    """Return the coordinator interval for a number of hours."""
    return timedelta(hours=hours)
