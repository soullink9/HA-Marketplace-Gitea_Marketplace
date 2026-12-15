"""The "Restart required" repair: its fix restarts Home Assistant."""

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.gitea_marketplace.const import DOMAIN
from custom_components.gitea_marketplace.installer import restart_issue_id
from custom_components.gitea_marketplace.repairs import RestartRequiredFixFlow, async_create_fix_flow


async def test_restart_fix_flow(hass: HomeAssistant) -> None:
    restarts = async_mock_service(hass, "homeassistant", "restart")
    issue_id = restart_issue_id("weather_station")
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="restart_required",
        translation_placeholders={"name": "Weather Station", "domain": "weather_station"},
    )

    flow = await async_create_fix_flow(hass, issue_id, None)
    assert isinstance(flow, RestartRequiredFixFlow)
    flow.hass = hass
    flow.handler = DOMAIN
    flow.issue_id = issue_id

    result = await flow.async_step_init()
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_restart"
    assert result["description_placeholders"] == {"name": "Weather Station", "domain": "weather_station"}
    assert restarts == []

    result = await flow.async_step_confirm_restart({})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(restarts) == 1


async def test_fix_flow_of_a_removed_issue(hass: HomeAssistant) -> None:
    flow = await async_create_fix_flow(hass, restart_issue_id("gone"), None)
    flow.hass = hass
    flow.handler = DOMAIN
    flow.issue_id = restart_issue_id("gone")
    result = await flow.async_step_init()
    assert result["description_placeholders"] == {"name": "", "domain": ""}


async def test_unknown_issue(hass: HomeAssistant) -> None:
    with pytest.raises(ValueError):
        await async_create_fix_flow(hass, "something_else", None)
