"""Config flow, reauthentication and options."""

from collections.abc import Generator
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.gitea_marketplace.api import GiteaAuthError, GiteaConnectionError, GiteaError
from custom_components.gitea_marketplace.config_flow import async_validate_repository
from custom_components.gitea_marketplace.const import (
    CONF_DISCOVERY,
    CONF_FORGE,
    CONF_INCLUDE_PRERELEASES,
    CONF_INCLUDE_PUBLIC_REPOSITORIES,
    CONF_NAME,
    CONF_OWNER,
    CONF_REF,
    CONF_REPOSITORIES,
    CONF_TOKEN,
    CONF_TRACK_BLUEPRINTS,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DOMAIN,
    FORGE_GITEA,
    FORGE_GITHUB,
)

from .conftest import make_entry, setup_entry
from .fake_gitea import BASE_URL, INSTANCE, TOKEN, USERNAME, FakeGitea, FakeRepo, integration_files

USER_INPUT = {
    CONF_URL: f"{BASE_URL}/",
    CONF_USERNAME: USERNAME,
    CONF_TOKEN: TOKEN,
    CONF_UPDATE_INTERVAL: 12,
    CONF_VERIFY_SSL: True,
}


@pytest.fixture
def flow_gitea(gitea: FakeGitea) -> Generator[FakeGitea]:
    """The fake Gitea, also for the client the config flow creates."""

    def create(session, base_url, token):
        gitea.token = token
        return gitea

    with patch("custom_components.gitea_marketplace.config_flow.GiteaClient", side_effect=create):
        yield gitea


async def start(hass: HomeAssistant, forge: str = FORGE_GITEA) -> dict:
    """Start setup and pick the kind of server from the first menu."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == [FORGE_GITEA, FORGE_GITHUB]
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": forge})


async def test_successful_setup(hass: HomeAssistant, flow_gitea: FakeGitea, config_dir: str) -> None:
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_FORGE: FORGE_GITEA,
        CONF_URL: BASE_URL,
        CONF_USERNAME: USERNAME,
        CONF_TOKEN: TOKEN,
        CONF_VERIFY_SSL: True,
    }
    assert result["options"][CONF_UPDATE_INTERVAL] == 12
    assert result["result"].unique_id == f"{INSTANCE}:{USERNAME}"
    # The token is never in the title.
    assert TOKEN not in result["title"]


async def test_invalid_token(hass: HomeAssistant, flow_gitea: FakeGitea) -> None:
    flow_gitea.valid_token = "another-token"
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_cannot_connect(hass: HomeAssistant, flow_gitea: FakeGitea) -> None:
    flow_gitea.fail_with = GiteaConnectionError("down")
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_username_mismatch(hass: HomeAssistant, flow_gitea: FakeGitea) -> None:
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_USERNAME: "someone-else"}
    )
    assert result["errors"] == {CONF_USERNAME: "username_mismatch"}


async def test_already_configured(hass: HomeAssistant, flow_gitea: FakeGitea, config_dir: str) -> None:
    make_entry().add_to_hass(hass)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_rejected_token_starts_reauth(
    hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str
) -> None:
    gitea.valid_token = "rotated-token"
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]

    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {CONF_TOKEN: "rotated-token"})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == "rotated-token"


async def test_options_settings(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU

    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_UPDATE_INTERVAL: 6,
            CONF_DISCOVERY: False,
            CONF_INCLUDE_PUBLIC_REPOSITORIES: False,
            CONF_INCLUDE_PRERELEASES: True,
            CONF_TRACK_BLUEPRINTS: False,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_UPDATE_INTERVAL] == 6
    assert entry.options[CONF_DISCOVERY] is False
    assert entry.options[CONF_INCLUDE_PUBLIC_REPOSITORIES] is False
    assert entry.options[CONF_INCLUDE_PRERELEASES] is True
    assert entry.options[CONF_TRACK_BLUEPRINTS] is False
    # The flow reloads the entry, which now doesn't follow blueprints.
    assert hass.data[DOMAIN].blueprints is None


async def test_add_repository_checks_access(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = gitea.add(FakeRepo("team", "private-thing"))
    repo.set_branch("main", integration_files("private_thing"), "a" * 40)
    repo.set_branch("develop", integration_files("private_thing"), "d" * 40)
    entry = await setup_entry(hass, {CONF_DISCOVERY: False})

    async def add(owner: str, name: str, ref: str = "") -> dict:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "add_repository"}
        )
        return await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_OWNER: owner, CONF_NAME: name, CONF_REF: ref}
        )

    assert (await add("team", "missing"))["errors"] == {"base": "repository_not_found"}
    assert (await add("team", "private-thing", "no-such-branch"))["errors"] == {"base": "ref_not_found"}

    result = await add("team", "private-thing", "develop")
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_REPOSITORIES] == [{CONF_OWNER: "team", CONF_NAME: "private-thing", CONF_REF: "develop"}]

    # The manually added repository is now listed, following its branch.
    coordinator = hass.config_entries.async_get_entry(entry.entry_id).runtime_data
    repository = coordinator.find_repository(f"{INSTANCE}/team/private-thing")
    assert repository is not None
    assert repository.available.ref == "develop"


async def test_remove_repository(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    entry = await setup_entry(hass, {CONF_REPOSITORIES: [{CONF_OWNER: "team", CONF_NAME: "thing", CONF_REF: None}]})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "remove_repository"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_REPOSITORIES: ["team/thing"]})
    await hass.async_block_till_done()
    assert entry.options[CONF_REPOSITORIES] == []


async def start_reconfigure(hass: HomeAssistant, entry) -> dict:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )


async def test_reconfigure_changes_address_and_token(
    hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str
) -> None:
    """http becoming https keeps the server's identity, so it is accepted."""
    entry = await setup_entry(hass)
    result = await start_reconfigure(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    gitea.valid_token = "new-token"
    new_url = BASE_URL.replace("https://", "http://")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: f"{new_url}/", CONF_TOKEN: "new-token", CONF_VERIFY_SSL: False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_URL] == new_url
    assert entry.data[CONF_TOKEN] == "new-token"
    assert entry.data[CONF_VERIFY_SSL] is False


async def test_reconfigure_refuses_another_server(
    hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str
) -> None:
    """Install records are tied to the server, so a different one is a new entry."""
    entry = await setup_entry(hass)
    result = await start_reconfigure(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "https://other.example.com", CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"
    assert entry.data[CONF_URL] == BASE_URL


@pytest.mark.parametrize(
    ("failure", "token", "error"),
    [
        (None, "wrong-token", "invalid_auth"),
        (GiteaConnectionError("down"), TOKEN, "cannot_connect"),
    ],
)
async def test_reconfigure_errors(
    hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str, failure, token, error
) -> None:
    entry = await setup_entry(hass)
    result = await start_reconfigure(hass, entry)
    gitea.fail_with = failure
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: BASE_URL, CONF_TOKEN: token, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    # Fixed, the same form goes through.
    gitea.fail_with = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: BASE_URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_other_account(
    hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str
) -> None:
    entry = await setup_entry(hass)
    result = await start_reconfigure(hass, entry)
    with patch.object(gitea, "get_user", return_value={"login": "someone-else"}):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: BASE_URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True}
        )
    assert result["errors"] == {"base": "username_mismatch"}


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (GiteaAuthError("rejected"), "invalid_auth"),
        (GiteaConnectionError("down"), "cannot_connect"),
        (GiteaError("something else"), "repository_not_found"),
    ],
)
async def test_repository_check_errors(gitea: FakeGitea, error: Exception, expected: str) -> None:
    gitea.fail_with = error
    assert await async_validate_repository(gitea, "team", "thing", None) == expected  # type: ignore[arg-type]


async def test_reauth_errors(hass: HomeAssistant, gitea: FakeGitea, flow_gitea: FakeGitea, config_dir: str) -> None:
    gitea.valid_token = "rotated-token"
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    [flow] = hass.config_entries.flow.async_progress()

    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_TOKEN: "still-wrong"})
    assert result["errors"] == {"base": "invalid_auth"}

    gitea.fail_with = GiteaConnectionError("down")
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_TOKEN: "rotated-token"})
    assert result["errors"] == {"base": "cannot_connect"}

    gitea.fail_with = None
    with patch.object(flow_gitea, "get_user", return_value={"login": "someone-else"}):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_TOKEN: "rotated-token"})
    assert result["errors"] == {"base": "username_mismatch"}


async def test_add_repository_while_not_connected(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    gitea.fail_with = GiteaConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "add_repository"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_OWNER: "team", CONF_NAME: "thing"}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_nothing_to_remove(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "remove_repository"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_repositories"


# ----------------------------------------------------------------------
# GitHub
# ----------------------------------------------------------------------


@pytest.fixture
def flow_github(gitea: FakeGitea) -> Generator[FakeGitea]:
    """The fake server, standing in for the GitHub client of the config flow and of setup."""

    def create(session, token):
        gitea.token = token
        return gitea

    with (
        patch("custom_components.gitea_marketplace.config_flow.GitHubClient", side_effect=create),
        patch("custom_components.gitea_marketplace.GitHubClient", side_effect=create),
    ):
        yield gitea


async def test_github_setup(hass: HomeAssistant, flow_github: FakeGitea, config_dir: str) -> None:
    result = await start(hass, FORGE_GITHUB)
    assert result["step_id"] == "github"

    flow_github.valid_token = "github-token"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}

    flow_github.fail_with = GiteaConnectionError("down")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "github-token"})
    assert result["errors"] == {"base": "cannot_connect"}

    flow_github.fail_with = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "github-token", CONF_UPDATE_INTERVAL: 6}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"{USERNAME} @ github.com"
    assert result["data"] == {
        CONF_FORGE: FORGE_GITHUB,
        CONF_URL: "https://github.com",
        CONF_USERNAME: USERNAME,
        CONF_TOKEN: "github-token",
        CONF_VERIFY_SSL: True,
    }
    assert result["options"][CONF_UPDATE_INTERVAL] == 6
    assert result["result"].unique_id == f"github.com:{USERNAME}"


async def test_github_reconfigure_and_options(hass: HomeAssistant, flow_github: FakeGitea, config_dir: str) -> None:
    result = await start(hass, FORGE_GITHUB)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    await hass.async_block_till_done()
    entry = result["result"]

    # Only the token can change: GitHub's address is fixed.
    result = await start_reconfigure(hass, entry)
    assert result["step_id"] == "reconfigure_github"
    flow_github.valid_token = "new-token"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "new-token"})
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_TOKEN] == "new-token"
    assert entry.data[CONF_URL] == "https://github.com"

    # GitHub has no "every public repository" switch.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert CONF_INCLUDE_PUBLIC_REPOSITORIES not in {str(key) for key in result["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_UPDATE_INTERVAL: 3, CONF_DISCOVERY: False, CONF_INCLUDE_PRERELEASES: True, CONF_TRACK_BLUEPRINTS: True},
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_UPDATE_INTERVAL] == 3
