"""Repairs: a restart button on the "Restart required" issue.

After Gitea Marketplace installs, updates or removes an integration, the
change only takes effect once Home Assistant restarts (see installer.py).
The issue it raises can be fixed from Settings > System > Repairs: the fix
asks once and then restarts Home Assistant, as the Home Assistant
Marketplace's own "Restart required" issue does.
"""

from typing import Any

from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
import probatio

from .const import DOMAIN
from .installer import RESTART_ISSUE_PREFIX


class RestartRequiredFixFlow(RepairsFlow):
    """Confirm, then restart Home Assistant."""

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> RepairsFlowResult:
        """Go straight to the confirmation."""
        return await self.async_step_confirm_restart()

    async def async_step_confirm_restart(self, user_input: dict[str, str] | None = None) -> RepairsFlowResult:
        """Show what needs the restart; restart once confirmed."""
        if user_input is not None:
            await self.hass.services.async_call("homeassistant", "restart")
            return self.async_create_entry(data={})

        issue = ir.async_get(self.hass).async_get_issue(DOMAIN, self.issue_id)
        placeholders = dict(issue.translation_placeholders or {}) if issue is not None else {}
        return self.async_show_form(
            step_id="confirm_restart",
            data_schema=probatio.Schema({}),
            description_placeholders={"name": placeholders.get("name", ""), "domain": placeholders.get("domain", "")},
        )


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
    *args: Any,
    **kwargs: Any,
) -> RepairsFlow:
    """Return the fix flow of an issue; every issue Gitea Marketplace raises is a restart."""
    if issue_id.startswith(RESTART_ISSUE_PREFIX):
        return RestartRequiredFixFlow()
    raise ValueError(f"Unknown issue: {issue_id}")
