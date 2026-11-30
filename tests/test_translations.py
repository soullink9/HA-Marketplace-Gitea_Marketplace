"""Translations: no URLs, every field explained, every name, icon and message present."""

import json
from pathlib import Path
import re

INTEGRATION = Path(__file__).resolve().parent.parent / "custom_components" / "gitea_marketplace"
TRANSLATIONS = json.loads((INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))
ICONS = json.loads((INTEGRATION / "icons.json").read_text(encoding="utf-8"))
URL = re.compile(r"https?://|www\.", re.IGNORECASE)


def strings(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from strings(value, f"{path}.{key}" if path else key)
    else:
        yield path, node


def test_no_urls_in_translations() -> None:
    """hassfest refuses URLs in translation strings; they come in as placeholders."""
    for path, text in strings(TRANSLATIONS):
        assert not URL.search(text), path


def test_every_field_has_a_description() -> None:
    for section in ("config", "options"):
        for step_id, step in TRANSLATIONS[section]["step"].items():
            for field in step.get("data", {}):
                assert field in step.get("data_description", {}), f"{section}.{step_id}.{field}"


def test_sensor_names_and_icons() -> None:
    """The English names are part of the entity IDs people use, so they never change."""
    names = {key: value["name"] for key, value in TRANSLATIONS["entity"]["sensor"].items()}
    assert names == {"integrations": "Integrations", "updates": "Updates"}
    assert set(ICONS["entity"]["sensor"]) == set(names)
    for icon in ICONS["entity"]["sensor"].values():
        assert icon["default"].startswith("mdi:")


def test_every_translation_key_used_in_code_exists() -> None:
    code = "\n".join(path.read_text(encoding="utf-8") for path in INTEGRATION.glob("*.py"))
    known = {*TRANSLATIONS["exceptions"], *TRANSLATIONS["issues"], *TRANSLATIONS["entity"]["sensor"]}
    for key in re.findall(r'translation_key="([a-z_]+)"', code):
        assert key in known, key
    for key in TRANSLATIONS["exceptions"]:
        assert f'translation_key="{key}"' in code, f"unused exception {key}"
