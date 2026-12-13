"""quality_scale.yaml: every rule of Home Assistant's quality scale, up to Platinum, is met or exempt.

hassfest checks this file only for integrations in Home Assistant core, so the same checks run here. The rule
list is Home Assistant's (script/hassfest/quality_scale.py, ALL_RULES); when Home Assistant adds a rule, add it
here and to the file.
"""

from pathlib import Path

import pytest
import yaml

QUALITY_SCALE = Path(__file__).parents[1] / "custom_components" / "gitea_marketplace" / "quality_scale.yaml"

RULES = {
    "bronze": [
        "action-setup",
        "appropriate-polling",
        "brands",
        "common-modules",
        "config-flow",
        "config-flow-test-coverage",
        "dependency-transparency",
        "docs-actions",
        "docs-conditions",
        "docs-high-level-description",
        "docs-installation-instructions",
        "docs-removal-instructions",
        "docs-triggers",
        "entity-event-setup",
        "entity-unique-id",
        "has-entity-name",
        "runtime-data",
        "test-before-configure",
        "test-before-setup",
        "unique-config-entry",
    ],
    "silver": [
        "action-exceptions",
        "config-entry-unloading",
        "docs-configuration-parameters",
        "docs-installation-parameters",
        "entity-unavailable",
        "integration-owner",
        "log-when-unavailable",
        "parallel-updates",
        "reauthentication-flow",
        "test-coverage",
    ],
    "gold": [
        "devices",
        "diagnostics",
        "discovery",
        "discovery-update-info",
        "docs-data-update",
        "docs-examples",
        "docs-known-limitations",
        "docs-supported-devices",
        "docs-supported-functions",
        "docs-troubleshooting",
        "docs-use-cases",
        "dynamic-devices",
        "entity-category",
        "entity-device-class",
        "entity-disabled-by-default",
        "entity-translations",
        "exception-translations",
        "icon-translations",
        "reconfiguration-flow",
        "repair-issues",
        "stale-devices",
    ],
    "platinum": ["async-dependency", "inject-websession", "strict-typing"],
}
ALL_RULES = [rule for rules in RULES.values() for rule in rules]


def load_rules() -> dict:
    return yaml.safe_load(QUALITY_SCALE.read_text(encoding="utf-8"))["rules"]


def test_every_rule_is_listed_once() -> None:
    assert len(ALL_RULES) == len(set(ALL_RULES)) == 54
    assert sorted(load_rules()) == sorted(ALL_RULES)


@pytest.mark.parametrize("rule", ALL_RULES)
def test_rule_is_done_or_exempt_with_a_reason(rule: str) -> None:
    entry = load_rules()[rule]
    if isinstance(entry, str):
        assert entry == "done", f"{rule} is {entry!r}"
        return
    assert set(entry) == {"status", "comment"}, rule
    assert entry["status"] in {"done", "exempt"}, f"{rule} is {entry['status']!r}"
    assert entry["comment"].strip(), f"{rule} needs a comment"


def test_documented_pages_exist() -> None:
    """A comment that names a page under docs/ names one that exists."""
    root = QUALITY_SCALE.parents[2]
    for rule, entry in load_rules().items():
        if isinstance(entry, dict):
            for word in entry["comment"].split():
                if word.startswith(("docs/", "README.md")):
                    page = word.rstrip(".,").split("#", 1)[0]
                    assert (root / page).is_file(), f"{rule} names {page}"
