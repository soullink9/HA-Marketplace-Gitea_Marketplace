"""One integration in several repositories (a Gitea repository and its GitHub mirror), and download counts."""

from pathlib import Path

from homeassistant.core import HomeAssistant

from custom_components.gitea_marketplace.const import DOMAIN
from custom_components.gitea_marketplace.models import integration_id
from custom_components.gitea_marketplace.websocket import _merge_sources, _primary

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")
MIRROR_ID = integration_id(f"{INSTANCE}/mirror/example", "example")


def add_example(gitea: FakeGitea, owner: str, version: str) -> FakeRepo:
    repo = gitea.add(FakeRepo(owner, "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release(f"v{version}", integration_files("example", version))
    return repo


async def client_for(hass: HomeAssistant, hass_ws_client):
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def call(message_type: str, **data):
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/{message_type}", **data})
        return await client.receive_json()

    return call


async def test_the_same_integration_twice_is_one_row(
    hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str
) -> None:
    add_example(gitea, "owner", "1.2.0")
    add_example(gitea, "mirror", "1.3.0")
    ws = await client_for(hass, hass_ws_client)

    [row] = (await ws("integrations"))["result"]["integrations"]
    # Not installed: the newest version is shown, every source is listed.
    assert row["id"] == MIRROR_ID
    assert [source["id"] for source in row["sources"]] == [MIRROR_ID, EXAMPLE_ID]
    assert row["sources"][1] == {
        "id": EXAMPLE_ID,
        "instance": INSTANCE,
        "repository": "owner/example",
        "repository_url": row["sources"][1]["repository_url"],
        "installed": False,
        "available_version": "1.2.0",
        "available_ref": "v1.2.0",
        "available_development": False,
        "downloads_latest": None,
        "downloads_total": None,
        "reachable": True,
    }

    # The details list the sources too, so one can be picked.
    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert [source["id"] for source in details["sources"]] == [MIRROR_ID, EXAMPLE_ID]

    # Installed from the older one: that one is shown, as installed.
    assert (await ws("install", integration_id=EXAMPLE_ID, confirm=True))["success"]
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["id"] == EXAMPLE_ID
    assert row["installed"] is True
    assert [(source["id"], source["installed"]) for source in row["sources"]] == [
        (EXAMPLE_ID, True),
        (MIRROR_ID, False),
    ]

    # Switching: installing from the other source replaces it.
    response = await ws("install", integration_id=MIRROR_ID, confirm=True, overwrite_existing=True)
    assert response["success"], response
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["id"] == MIRROR_ID
    assert row["installed_version"] == "1.3.0"
    assert Path(config_dir, "custom_components", "example", "manifest.json").is_file()


def row(source: str, instance: str = INSTANCE, version: str | None = "1.0.0", installed: bool = False) -> dict:
    return {
        "id": f"{instance}/{source}#example",
        "domain": "example",
        "instance": instance,
        "repository": source,
        "repository_url": None,
        "installed": installed,
        "available_version": version,
        "available_ref": f"v{version}" if version else None,
        "available_development": False,
        "downloads_latest": None,
        "downloads_total": None,
        "reachable": True,
    }


def test_a_gitea_server_is_preferred_over_its_github_mirror() -> None:
    github = row("soul/example", "github.com")
    gitea = row("soul/example", "git.home.lan")
    assert _primary([github, gitea]) is gitea
    # Unless GitHub has a newer version.
    newer = row("soul/example", "github.com", "1.1.0")
    assert _primary([newer, gitea]) is newer
    # Something to install wins over nothing.
    empty = row("soul/example", "git.home.lan", None)
    assert _primary([empty, github]) is github
    # The installed source always wins.
    installed = row("soul/example", "github.com", "0.9.0", installed=True)
    assert _primary([gitea, newer, installed]) is installed


def test_merge_keeps_other_integrations_apart_and_in_order() -> None:
    rows = [
        row("a/alpha") | {"domain": "alpha"},
        row("soul/example", "github.com"),
        row("soul/example", "git.home.lan"),
    ]
    merged = _merge_sources(rows)
    assert [item["domain"] for item in merged] == ["alpha", "example"]
    assert merged[1]["instance"] == "git.home.lan"
    assert [source["instance"] for source in merged[1]["sources"]] == ["git.home.lan", "github.com"]
    assert len(merged[0]["sources"]) == 1


# ----------------------------------------------------------------------
# Download counts, as Gitea and GitHub report them
# ----------------------------------------------------------------------


def test_release_downloads_add_up_the_attachments() -> None:
    from custom_components.gitea_marketplace.repository import release_downloads

    assert release_downloads({"assets": [{"download_count": 3}, {"download_count": 4}]}) == 7
    assert release_downloads({"assets": [{"download_count": 3}, {"download_count": -1}, {"name": "x"}, "junk"]}) == 3
    assert release_downloads({"assets": []}) is None
    assert release_downloads({}) is None


async def test_download_counts_in_the_panel(
    hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str
) -> None:
    repo = add_example(gitea, "owner", "1.2.0")
    repo.add_release("v1.0.0", integration_files("example", "1.0.0"))
    repo.add_release("v1.1.0", integration_files("example", "1.1.0"))  # no attachments: not counted
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    by_tag = {release["tag_name"]: release for release in repo.releases}
    by_tag["v1.3.0"]["assets"] = [{"name": "example.zip", "download_count": 40}]
    by_tag["v1.2.0"]["assets"] = [
        {"name": "example.zip", "download_count": 100},
        {"name": "a.txt", "download_count": 2},
    ]
    by_tag["v1.0.0"]["assets"] = [{"name": "example.zip", "download_count": 8}]
    ws = await client_for(hass, hass_ws_client)

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert (row["downloads_latest"], row["downloads_total"]) == (40, 150)
    assert row["sources"][0]["downloads_total"] == 150

    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert {release["tag"]: release["downloads"] for release in details["releases"]} == {
        "v1.3.0": 40,
        "v1.2.0": 102,
        "v1.1.0": None,
        "v1.0.0": 8,
    }


async def test_no_attachments_no_counts(hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str) -> None:
    add_example(gitea, "owner", "1.2.0")
    ws = await client_for(hass, hass_ws_client)
    [row] = (await ws("integrations"))["result"]["integrations"]
    assert (row["downloads_latest"], row["downloads_total"]) == (None, None)
