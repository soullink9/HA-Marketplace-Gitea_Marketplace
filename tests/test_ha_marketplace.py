"""Integrations managed by the Home Assistant Marketplace, and taking control of them."""

import json
import os
from pathlib import Path

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.gitea_marketplace.const import DOMAIN
from custom_components.gitea_marketplace.ha_marketplace import HaMarketplaceEntry, parse_marketplace_repositories
from custom_components.gitea_marketplace.models import integration_id
from custom_components.gitea_marketplace.websocket import _ha_marketplace_newer_source

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, manifest

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")


def marketplace_storage(*entries: dict) -> dict:
    """The layout of <config>/.storage/marketplace.repositories."""
    return {
        "version": 1,
        "minor_version": 1,
        "key": "marketplace.repositories",
        "data": {str(index): entry for index, entry in enumerate(entries, start=1)},
    }


def marketplace_integration(domain: str, installed: bool = True, **extra) -> dict:
    return {
        "category": "integration",
        "domain": domain,
        "full_name": f"someone/{domain}",
        "installed": installed,
        "version_installed": "0.9.0",
        **extra,
    }


def write_marketplace(config_dir: str, *entries: dict, file_name: str = "marketplace.repositories") -> Path:
    storage = Path(config_dir) / ".storage"
    storage.mkdir(exist_ok=True)
    path = storage / file_name
    path.write_text(json.dumps(marketplace_storage(*entries)))
    return path


def put_on_disk(config_dir: str, domain: str = "example") -> Path:
    directory = Path(config_dir) / "custom_components" / domain
    directory.mkdir(parents=True)
    (directory / "manifest.json").write_bytes(manifest(domain, "0.9.0"))
    return directory


# ---------------------------------------------------------------------
# Reading the Home Assistant Marketplace's data
# ---------------------------------------------------------------------


def test_parse_only_installed_integrations() -> None:
    found = parse_marketplace_repositories(
        marketplace_storage(
            marketplace_integration("example"),
            marketplace_integration("not_installed", installed=False),
            {"category": "plugin", "domain": "card", "installed": True},
            marketplace_integration("../escape"),
            {"category": "integration", "installed": True},
            "not a dict",
        )
    )
    assert list(found) == ["example"]
    assert found["example"].repository == "someone/example"
    assert found["example"].version == "0.9.0"


@pytest.mark.parametrize("raw", [None, [], {"data": []}, {"data": None}, "text"])
def test_parse_unexpected_formats(raw) -> None:
    assert parse_marketplace_repositories(raw) == {}


# ---------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------


@pytest.fixture
async def ws(hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str):
    repo = gitea.add(FakeRepo("owner", "example", description="An example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("v1.2.0", integration_files("example", "1.2.0"))
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def call(message_type: str, **data):
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/{message_type}", **data})
        return await client.receive_json()

    return call


async def test_no_ha_marketplace(ws) -> None:
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is False
    assert row["ha_marketplace_repository"] is None


async def test_ha_marketplace_managed_is_shown(ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is True
    assert row["ha_marketplace_repository"] == "someone/example"
    assert row["ha_marketplace_version"] == "0.9.0"
    assert row["installed"] is False

    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert details["ha_marketplace_managed"] is True


async def test_ha_marketplace_listing_without_files_is_ignored(ws, config_dir: str) -> None:
    # The Home Assistant Marketplace lists it, but custom_components/example is gone.
    write_marketplace(config_dir, marketplace_integration("example"))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is False


async def test_install_refused_while_ha_marketplace_manages(ws, config_dir: str) -> None:
    directory = put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))

    # Not even replacing the existing directory is enough.
    response = await ws("install", integration_id=EXAMPLE_ID, confirm=True, overwrite_existing=True)
    assert response["error"]["code"] == "ha_marketplace_managed"
    assert json.loads((directory / "manifest.json").read_text())["version"] == "0.9.0"


async def test_take_control_from_ha_marketplace(ws, config_dir: str) -> None:
    directory = put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))

    response = await ws("install", integration_id=EXAMPLE_ID, confirm=True, take_over_from_ha_marketplace=True)
    assert response["success"]
    assert json.loads((directory / "manifest.json").read_text())["version"] == "1.2.0"

    # Managed here from now on, though the Home Assistant Marketplace still lists it.
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is False
    assert row["installed"] is True
    assert (Path(config_dir) / ".storage" / "marketplace.repositories").is_file()


async def test_ha_marketplace_file_change_is_noticed(ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", installed=False))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is False

    write_marketplace(config_dir, marketplace_integration("example"))
    path = Path(config_dir) / ".storage" / "marketplace.repositories"
    stat = path.stat()
    # Make sure the modification time differs on file systems with coarse times.
    os.utime(path, (stat.st_atime, stat.st_mtime + 5))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is True


async def test_broken_ha_marketplace_file(ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    storage = Path(config_dir) / ".storage"
    storage.mkdir(exist_ok=True)
    (storage / "marketplace.repositories").write_text("{not json")
    response = await ws("integrations")
    assert response["success"]
    assert response["result"]["integrations"][0]["ha_marketplace_managed"] is False


async def test_legacy_file_before_adoption(ws, config_dir: str) -> None:
    """Before Home Assistant has adopted the old file, that one is read."""
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"), file_name="hacs.repositories")
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is True


async def test_current_file_wins_over_legacy(ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"), file_name="hacs.repositories")
    write_marketplace(config_dir, marketplace_integration("example", installed=False))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is False


async def test_real_layout(ws, config_dir: str) -> None:
    """An entry as Home Assistant 2026.11 saves it: defaults left out, extra keys."""
    put_on_disk(config_dir)
    write_marketplace(
        config_dir,
        {
            "repository_manifest": {"name": "Example", "homeassistant": "2026.11.0"},
            "full_name": "someone/example",
            "authors": ["@someone"],
            "category": "integration",
            "domain": "example",
            "installed": True,
            "last_version": "0.9.0",
            "version_installed": "0.9.0",
            "last_fetched": 1764400000.0,
        },
        {"full_name": "someone/card", "category": "plugin", "installed": True},
        {"full_name": "someone/not_installed", "category": "integration", "domain": "other"},
    )
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_managed"] is True
    assert row["ha_marketplace_repository"] == "someone/example"
    assert row["ha_marketplace_version"] == "0.9.0"


# ---------------------------------------------------------------------
# Updates the Home Assistant Marketplace offers
# ---------------------------------------------------------------------


def test_parse_latest_version_and_id() -> None:
    found = parse_marketplace_repositories(
        marketplace_storage(
            marketplace_integration("example", last_version="1.0.0"),
            marketplace_integration(
                "branch", version_installed=None, installed_commit="abc1234", last_commit="def5678", last_version="2.0"
            ),
        )
    )
    assert found["example"].repository_id == "1"
    assert found["example"].latest_version == "1.0.0"
    assert found["example"].url == "/marketplace/repository/1"
    # Installed from the default branch: commits are compared, not releases.
    assert found["branch"].version == "abc1234"
    assert found["branch"].latest_version == "def5678"


def test_url_without_id() -> None:
    assert HaMarketplaceEntry(domain="example", repository=None, version=None).url == "/marketplace"


async def test_no_update_in_ha_marketplace(ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version="0.9.0"))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is False
    assert row["ha_marketplace_latest_version"] is None
    assert row["ha_marketplace_url"] == "/marketplace/repository/1"


async def test_update_from_ha_marketplace_storage(ws, config_dir: str) -> None:
    # No update entity (the Home Assistant Marketplace isn't loaded): its file tells.
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version="1.0.0"))
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is True
    assert row["ha_marketplace_latest_version"] == "1.0.0"

    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert details["ha_marketplace_update_available"] is True
    assert details["ha_marketplace_url"] == "/marketplace/repository/1"


def register_update_entity(hass: HomeAssistant, state: str, **attributes) -> None:
    """The update entity the Home Assistant Marketplace keeps for repository 1."""
    entry = er.async_get(hass).async_get_or_create("update", "marketplace", "1", suggested_object_id="example")
    hass.states.async_set(entry.entity_id, state, attributes)


async def test_update_from_ha_marketplace_entity(hass: HomeAssistant, ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    # The file is older than what the entity knows.
    write_marketplace(config_dir, marketplace_integration("example", last_version="0.9.0"))
    register_update_entity(hass, STATE_ON, installed_version="0.9.0", latest_version="1.1.0")
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is True
    assert row["ha_marketplace_latest_version"] == "1.1.0"


async def test_entity_without_update_wins_over_storage(hass: HomeAssistant, ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version="1.0.0"))
    register_update_entity(hass, STATE_OFF, installed_version="1.0.0", latest_version="1.0.0")
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is False


async def test_unavailable_entity_falls_back_to_storage(hass: HomeAssistant, ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version="1.0.0"))
    register_update_entity(hass, STATE_UNAVAILABLE)
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is True
    assert row["ha_marketplace_latest_version"] == "1.0.0"


async def test_entity_update_without_versions(hass: HomeAssistant, ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))
    register_update_entity(hass, STATE_ON)
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["ha_marketplace_update_available"] is True
    assert row["ha_marketplace_latest_version"] is None


# ---------------------------------------------------------------------
# Newer versions in the repositories an integration is in
# ---------------------------------------------------------------------


def add_mirror(gitea: FakeGitea, version: str, prerelease: bool = False) -> str:
    """The same integration in a second repository; returns its id."""
    repo = gitea.add(FakeRepo("mirror", "example"))
    repo.set_branch("main", integration_files("example"), "b" * 40)
    repo.add_release(f"v{version}", integration_files("example", version), prerelease=prerelease)
    return integration_id(f"{INSTANCE}/mirror/example", "example")


async def newer_source(ws) -> dict | None:
    [row] = (await ws("integrations"))["result"]["integrations"]
    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert details["ha_marketplace_newer_source"] == row["ha_marketplace_newer_source"]
    return row["ha_marketplace_newer_source"]


async def test_newer_release_in_a_source(hass: HomeAssistant, ws, config_dir: str) -> None:
    # The Home Assistant Marketplace is up to date with GitHub; Gitea is ahead.
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version="0.9.0"))
    register_update_entity(hass, STATE_OFF, installed_version="0.9.0", latest_version="0.9.0")
    assert await newer_source(ws) == {
        "id": EXAMPLE_ID,
        "instance": INSTANCE,
        "repository": "owner/example",
        "version": "1.2.0",
        "same_repository": False,
    }


async def test_newest_of_several_sources(ws, gitea: FakeGitea, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))
    mirror = add_mirror(gitea, "1.4.0")
    await ws("refresh")
    found = await newer_source(ws)
    assert found is not None
    assert (found["id"], found["version"]) == (mirror, "1.4.0")


@pytest.mark.parametrize("latest", ["1.2.0", "v1.2.0", "2.0.0"])
async def test_source_not_ahead_of_ha_marketplace(ws, config_dir: str, latest: str) -> None:
    # Its update is the same version or newer: that one is flagged already.
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", last_version=latest))
    assert await newer_source(ws) is None


async def test_version_skipped_in_ha_marketplace(hass: HomeAssistant, ws, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))
    register_update_entity(hass, STATE_OFF, installed_version="0.9.0", latest_version="1.2.0", skipped_version="1.2.0")
    assert await newer_source(ws) is None


async def test_branch_install_compares_the_version_on_disk(ws, config_dir: str) -> None:
    directory = put_on_disk(config_dir)
    # A commit of digits only would pass for a (huge) version.
    branch = {"version_installed": None, "installed_commit": "1234567", "last_commit": "7654321"}
    write_marketplace(config_dir, marketplace_integration("example", **branch))
    found = await newer_source(ws)
    assert found is not None
    assert found["version"] == "1.2.0"

    (directory / "manifest.json").write_bytes(manifest("example", "1.2.0"))
    os.utime(write_marketplace(config_dir, marketplace_integration("example", **branch)), (1, 1))
    assert await newer_source(ws) is None


@pytest.mark.parametrize("content", ["not json", "[]", '{"version": 3}', None])
async def test_nothing_to_compare_with(ws, config_dir: str, content: str | None) -> None:
    path = put_on_disk(config_dir) / "manifest.json"
    if content is None:
        path.unlink()
    else:
        path.write_text(content)
    write_marketplace(config_dir, marketplace_integration("example", version_installed="nightly"))
    assert await newer_source(ws) is None


async def test_development_version_is_not_flagged(ws, gitea: FakeGitea, config_dir: str) -> None:
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example", version_installed="1.2.0"))
    repo = gitea.add(FakeRepo("mirror", "example"))
    repo.set_branch("main", integration_files("example", "9.0.0"), "b" * 40)
    await ws("refresh")
    assert await newer_source(ws) is None


async def test_not_managed_there_has_no_newer_source(ws) -> None:
    assert await newer_source(ws) is None


async def test_the_repository_it_follows_is_named_first(hass: HomeAssistant, ws, config_dir: str) -> None:
    """The same new version on Gitea and in its own GitHub repository: it can be installed there."""
    put_on_disk(config_dir)
    write_marketplace(config_dir, marketplace_integration("example"))
    await ws("integrations")

    def source(instance: str, repository: str, version: str) -> dict:
        return {
            "id": f"{instance}/{repository}#example",
            "instance": instance,
            "repository": repository,
            "available_version": version,
            "available_development": False,
        }

    def find(*sources: dict) -> dict:
        row = {"domain": "example", "ha_marketplace_managed": True, "sources": list(sources)}
        found = _ha_marketplace_newer_source(hass.data[DOMAIN], row)
        assert found is not None
        return found

    gitea, github = source("git.home.lan", "me/example", "1.2.0"), source("github.com", "Someone/Example", "1.2.0")
    assert find(gitea, github)["same_repository"] is True
    assert find(github, gitea)["same_repository"] is True
    # A newer one on Gitea still wins.
    ahead = source("git.home.lan", "me/example", "1.4.0")
    assert find(github, ahead) == find(ahead, github)
    assert find(github, ahead)["instance"] == "git.home.lan"
    # A fork on GitHub is not the repository it follows.
    assert find(source("github.com", "other/example", "1.2.0"))["same_repository"] is False
