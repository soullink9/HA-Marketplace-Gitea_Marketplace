"""Config flow: connect to a Gitea server or a GitHub account, and change settings later.

Setup first asks which: a Gitea server (its URL, the username, a personal
access token, certificate verification and the update interval) or GitHub
(a personal access token and the update interval). The token is checked
against the server before anything is saved, and is kept only in the config
entry (Home Assistant's storage for credentials).

The options flow is the only place for settings: the update interval,
discovery, pre-releases and blueprint updates, and repositories added or
removed by hand. The panel has no settings of its own.
"""

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import probatio

from .api import (
    GiteaAuthError,
    GiteaClient,
    GiteaConnectionError,
    GiteaError,
    GiteaNotFoundError,
    GiteaPermissionError,
    instance_id,
    normalize_base_url,
)
from .const import (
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
    DEFAULT_DISCOVERY,
    DEFAULT_INCLUDE_PRERELEASES,
    DEFAULT_INCLUDE_PUBLIC_REPOSITORIES,
    DEFAULT_TRACK_BLUEPRINTS,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    FORGE_GITEA,
    FORGE_GITHUB,
    MAX_UPDATE_INTERVAL_HOURS,
    MIN_UPDATE_INTERVAL_HOURS,
    NAME,
)
from .github import GITHUB_URL, GitHubClient
from .repository import async_check_repository_access

EXAMPLE_URL = "https://gitea.example.com"


class CannotConnect(Exception):
    """Gitea could not be reached."""


class InvalidAuth(Exception):
    """The token was rejected."""


class UsernameMismatch(Exception):
    """The token belongs to another account than the username given."""


async def async_validate_credentials(
    hass: HomeAssistant,
    url: str,
    username: str | None,
    token: str,
    verify_ssl: bool,
    forge: str = FORGE_GITEA,
) -> str:
    """Check the token against Gitea or GitHub; return the account's login name.

    With a username, the token must belong to that account. A new GitHub
    account has none: the token says whose it is.
    """
    session = async_get_clientsession(hass, verify_ssl=verify_ssl)
    client: GiteaClient
    if forge == FORGE_GITHUB:
        client = GitHubClient(session, token)
    else:
        client = GiteaClient(session, url, token)
    try:
        user = await client.get_user()
    except GiteaAuthError as err:
        raise InvalidAuth from err
    except GiteaError as err:
        raise CannotConnect from err
    login = user.get("login") or ""
    if not login or (username is not None and login.lower() != username.strip().lower()):
        raise UsernameMismatch
    return login


async def async_validate_repository(client: GiteaClient, owner: str, name: str, ref: str | None) -> str | None:
    """Check a manually added repository; return an error key or None.

    The account must be able to read it, and a given branch or tag must
    exist.
    """
    try:
        data = await async_check_repository_access(client, owner, name)
    except GiteaAuthError:
        return "invalid_auth"
    except GiteaNotFoundError, GiteaPermissionError:
        return "repository_not_found"
    except GiteaConnectionError:
        return "cannot_connect"
    except GiteaError:
        return "repository_not_found"

    if ref and ref != data.get("default_branch"):
        tags = [tag.get("name") for tag in await client.list_tags(owner, name)]
        if ref not in tags:
            try:
                await client.get_branch(owner, name, ref)
            except GiteaNotFoundError:
                return "ref_not_found"
    return None


def _interval_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_UPDATE_INTERVAL_HOURS,
            max=MAX_UPDATE_INTERVAL_HOURS,
            step=1,
            unit_of_measurement="h",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _token_selector() -> selector.TextSelector:
    return selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))


def _forge(entry: ConfigEntry) -> str:
    """Whether an entry is a Gitea server or GitHub (older entries are Gitea)."""
    forge: str = entry.data.get(CONF_FORGE, FORGE_GITEA)
    return forge


def _forge_name(entry: ConfigEntry) -> str:
    return "GitHub" if _forge(entry) == FORGE_GITHUB else "Gitea"


class GiteaMarketplaceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Connect Home Assistant to a Gitea server or a GitHub account."""

    # Bump MINOR_VERSION (or VERSION, for a change older code can't read)
    # whenever what is stored in entry.data or entry.options changes, and add
    # the step to async_migrate_entry in __init__.py.
    VERSION = 1
    MINOR_VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask where the integrations come from: a Gitea server or GitHub."""
        return self.async_show_menu(
            step_id="user", menu_options=[FORGE_GITEA, FORGE_GITHUB], description_placeholders={"name": NAME}
        )

    async def async_step_github(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a GitHub token, and check it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                login = await async_validate_credentials(
                    self.hass, GITHUB_URL, None, user_input[CONF_TOKEN], True, FORGE_GITHUB
                )
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except CannotConnect, UsernameMismatch:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{instance_id(GITHUB_URL)}:{login.lower()}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"{login} @ {instance_id(GITHUB_URL)}",
                    data={
                        CONF_FORGE: FORGE_GITHUB,
                        CONF_URL: GITHUB_URL,
                        CONF_USERNAME: login,
                        CONF_TOKEN: user_input[CONF_TOKEN],
                        CONF_VERIFY_SSL: True,
                    },
                    options={
                        CONF_UPDATE_INTERVAL: int(user_input[CONF_UPDATE_INTERVAL]),
                        CONF_DISCOVERY: DEFAULT_DISCOVERY,
                        CONF_INCLUDE_PRERELEASES: DEFAULT_INCLUDE_PRERELEASES,
                        CONF_REPOSITORIES: [],
                    },
                )

        defaults = user_input or {}
        return self.async_show_form(
            step_id="github",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_TOKEN): _token_selector(),
                    probatio.Required(
                        CONF_UPDATE_INTERVAL,
                        default=defaults.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS),
                    ): _interval_selector(),
                }
            ),
            errors=errors,
            description_placeholders={"name": NAME},
        )

    async def async_step_gitea(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the Gitea address, account and token, and check them."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_base_url(user_input[CONF_URL])
            username = user_input[CONF_USERNAME].strip()
            try:
                login = await async_validate_credentials(
                    self.hass, url, username, user_input[CONF_TOKEN], user_input[CONF_VERIFY_SSL]
                )
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except UsernameMismatch:
                errors[CONF_USERNAME] = "username_mismatch"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                # One entry per account per Gitea server; several servers
                # (or accounts) can each have their own entry.
                await self.async_set_unique_id(f"{instance_id(url)}:{login.lower()}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"{login} @ {instance_id(url)}",
                    data={
                        CONF_FORGE: FORGE_GITEA,
                        CONF_URL: url,
                        CONF_USERNAME: login,
                        CONF_TOKEN: user_input[CONF_TOKEN],
                        CONF_VERIFY_SSL: user_input[CONF_VERIFY_SSL],
                    },
                    options={
                        CONF_UPDATE_INTERVAL: int(user_input[CONF_UPDATE_INTERVAL]),
                        CONF_DISCOVERY: DEFAULT_DISCOVERY,
                        CONF_INCLUDE_PUBLIC_REPOSITORIES: DEFAULT_INCLUDE_PUBLIC_REPOSITORIES,
                        CONF_INCLUDE_PRERELEASES: DEFAULT_INCLUDE_PRERELEASES,
                        CONF_REPOSITORIES: [],
                    },
                )

        defaults = user_input or {}
        schema = probatio.Schema(
            {
                probatio.Required(CONF_URL, default=defaults.get(CONF_URL, "")): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
                probatio.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
                probatio.Required(CONF_TOKEN): _token_selector(),
                probatio.Required(
                    CONF_UPDATE_INTERVAL,
                    default=defaults.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS),
                ): _interval_selector(),
                probatio.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)): bool,
            }
        )
        return self.async_show_form(
            step_id="gitea",
            data_schema=schema,
            errors=errors,
            # Example addresses go in as placeholders: hassfest refuses URLs
            # written into translation strings.
            description_placeholders={"name": NAME, "example_url": EXAMPLE_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Gitea rejected the token: ask for a new one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new token and check it before saving it."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await async_validate_credentials(
                    self.hass,
                    entry.data[CONF_URL],
                    entry.data[CONF_USERNAME],
                    user_input[CONF_TOKEN],
                    entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                    _forge(entry),
                )
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except UsernameMismatch:
                errors["base"] = "username_mismatch"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: user_input[CONF_TOKEN]})

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema({probatio.Required(CONF_TOKEN): _token_selector()}),
            errors=errors,
            description_placeholders={
                CONF_USERNAME: entry.data[CONF_USERNAME],
                CONF_URL: entry.data[CONF_URL],
                "forge": _forge_name(entry),
            },
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address, token or certificate check of the same account on the same server.

        The address may change only in ways that keep the server's identity
        (host, port and path), such as http becoming https: every install
        record and repository id is tied to it.
        """
        entry = self._get_reconfigure_entry()
        github = _forge(entry) == FORGE_GITHUB
        errors: dict[str, str] = {}
        if user_input is not None:
            if github:
                # GitHub's address never changes; only the token can.
                user_input = {CONF_URL: GITHUB_URL, CONF_VERIFY_SSL: True, **user_input}
            url = normalize_base_url(user_input[CONF_URL])
            try:
                login = await async_validate_credentials(
                    self.hass,
                    url,
                    entry.data[CONF_USERNAME],
                    user_input[CONF_TOKEN],
                    user_input[CONF_VERIFY_SSL],
                    _forge(entry),
                )
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except UsernameMismatch:
                errors["base"] = "username_mismatch"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{instance_id(url)}:{login.lower()}")
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_URL: url,
                        CONF_TOKEN: user_input[CONF_TOKEN],
                        CONF_VERIFY_SSL: user_input[CONF_VERIFY_SSL],
                    },
                )

        defaults = user_input or entry.data
        if github:
            return self.async_show_form(
                step_id="reconfigure_github",
                data_schema=probatio.Schema({probatio.Required(CONF_TOKEN): _token_selector()}),
                errors=errors,
                description_placeholders={CONF_USERNAME: entry.data[CONF_USERNAME]},
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_URL, default=defaults.get(CONF_URL, "")): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                    ),
                    probatio.Required(CONF_TOKEN): _token_selector(),
                    probatio.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)): bool,
                }
            ),
            errors=errors,
            description_placeholders={CONF_USERNAME: entry.data[CONF_USERNAME], CONF_URL: entry.data[CONF_URL]},
        )

    async def async_step_reconfigure_github(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The form of a GitHub account's reconfigure step: only the token."""
        return await self.async_step_reconfigure(user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow (settings and repositories added by hand)."""
        return GiteaMarketplaceOptionsFlow()


class GiteaMarketplaceOptionsFlow(OptionsFlowWithReload):
    """Settings, and repositories added by hand.

    Home Assistant reloads the entry when the flow saves changed options.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Offer the settings and the repository steps."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["settings", "add_repository", "remove_repository"],
        )

    def _options(self) -> dict[str, Any]:
        options = dict(self.config_entry.options)
        options.setdefault(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS)
        options.setdefault(CONF_DISCOVERY, DEFAULT_DISCOVERY)
        options.setdefault(CONF_INCLUDE_PUBLIC_REPOSITORIES, DEFAULT_INCLUDE_PUBLIC_REPOSITORIES)
        options.setdefault(CONF_INCLUDE_PRERELEASES, DEFAULT_INCLUDE_PRERELEASES)
        options.setdefault(CONF_TRACK_BLUEPRINTS, DEFAULT_TRACK_BLUEPRINTS)
        options.setdefault(CONF_REPOSITORIES, [])
        return options

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the update interval, discovery, pre-releases and blueprint checks."""
        options = self._options()
        if user_input is not None:
            options[CONF_UPDATE_INTERVAL] = int(user_input[CONF_UPDATE_INTERVAL])
            options[CONF_DISCOVERY] = user_input[CONF_DISCOVERY]
            if CONF_INCLUDE_PUBLIC_REPOSITORIES in user_input:
                options[CONF_INCLUDE_PUBLIC_REPOSITORIES] = user_input[CONF_INCLUDE_PUBLIC_REPOSITORIES]
            options[CONF_INCLUDE_PRERELEASES] = user_input[CONF_INCLUDE_PRERELEASES]
            options[CONF_TRACK_BLUEPRINTS] = user_input[CONF_TRACK_BLUEPRINTS]
            return self.async_create_entry(data=options)

        fields: dict[Any, Any] = {
            probatio.Required(CONF_UPDATE_INTERVAL, default=options[CONF_UPDATE_INTERVAL]): _interval_selector(),
            probatio.Required(CONF_DISCOVERY, default=options[CONF_DISCOVERY]): bool,
        }
        # GitHub can't list every public repository (see github.py).
        if _forge(self.config_entry) == FORGE_GITEA:
            fields[
                probatio.Required(CONF_INCLUDE_PUBLIC_REPOSITORIES, default=options[CONF_INCLUDE_PUBLIC_REPOSITORIES])
            ] = bool
        fields[probatio.Required(CONF_INCLUDE_PRERELEASES, default=options[CONF_INCLUDE_PRERELEASES])] = bool
        fields[probatio.Required(CONF_TRACK_BLUEPRINTS, default=options[CONF_TRACK_BLUEPRINTS])] = bool
        return self.async_show_form(step_id="settings", data_schema=probatio.Schema(fields))

    async def async_step_add_repository(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a repository by hand, once Gitea confirms the account can read it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            owner = user_input[CONF_OWNER].strip()
            name = user_input[CONF_NAME].strip()
            ref = (user_input.get(CONF_REF) or "").strip() or None
            if self.config_entry.state is ConfigEntryState.LOADED:
                client = self.config_entry.runtime_data.client
                error = await async_validate_repository(client, owner, name, ref)
            else:
                # Not connected (Gitea unreachable or the token rejected),
                # so access can't be checked.
                error = "cannot_connect"
            if error is not None:
                errors["base"] = error
            else:
                options = self._options()
                options[CONF_REPOSITORIES] = add_manual_repository(options[CONF_REPOSITORIES], owner, name, ref)
                return self.async_create_entry(data=options)

        return self.async_show_form(
            step_id="add_repository",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_OWNER): str,
                    probatio.Required(CONF_NAME): str,
                    probatio.Optional(CONF_REF): str,
                }
            ),
            errors=errors,
        )

    async def async_step_remove_repository(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Remove repositories that were added by hand."""
        options = self._options()
        repositories = options[CONF_REPOSITORIES]
        if not repositories:
            return self.async_abort(reason="no_repositories")
        if user_input is not None:
            remove = set(user_input[CONF_REPOSITORIES])
            options[CONF_REPOSITORIES] = [
                item for item in repositories if f"{item[CONF_OWNER]}/{item[CONF_NAME]}" not in remove
            ]
            return self.async_create_entry(data=options)

        choices = [f"{item[CONF_OWNER]}/{item[CONF_NAME]}" for item in repositories]
        return self.async_show_form(
            step_id="remove_repository",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_REPOSITORIES): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=choices, multiple=True)
                    )
                }
            ),
        )


def add_manual_repository(
    repositories: list[dict[str, Any]], owner: str, name: str, ref: str | None
) -> list[dict[str, Any]]:
    """Return the list with a repository added, or its ref updated if present."""
    full_name = f"{owner}/{name}".lower()
    kept = [item for item in repositories if f"{item[CONF_OWNER]}/{item[CONF_NAME]}".lower() != full_name]
    return [*kept, {CONF_OWNER: owner, CONF_NAME: name, CONF_REF: ref}]
