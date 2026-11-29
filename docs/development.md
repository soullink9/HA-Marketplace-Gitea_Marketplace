# Development

## Layout

```
custom_components/gitea_marketplace/
  __init__.py        set-up and unloading of each Gitea instance
  manifest.json      integration metadata; its "version" is the version
  config_flow.py     connecting a Gitea server, reauthentication, options
  const.py           constants and configuration keys
  api.py             Gitea REST API client
  models.py          repository, integration, release and install record data
  version.py         tag names, version comparison, latest release
  repository.py      repository discovery and metadata (manifest.json, hacs.json)
  coordinator.py     scheduled synchronisation, one per Gitea instance
  manager.py         shared state across instances: records, installer, lookups
  storage.py         install records in Home Assistant storage
  installer.py       install, update, removal, backup and rollback
  update.py          update entities
  sensor.py          status sensors
  diagnostics.py     diagnostics without credentials
  strings.json       translations source; translations/en.json is a copy
tests/               pytest tests with Home Assistant's test framework
docs/                documentation
```

The Gitea API is reached only through `api.py`; discovery, the installer and the entities never make HTTP requests themselves. Tests replace the client with an in-memory Gitea (`tests/fake_gitea.py`); `tests/test_api.py` tests the client itself against mocked HTTP responses.

## Tests

Python 3.14 (what Home Assistant 2026.10 needs):

```
python -m venv .venv
. .venv/bin/activate
pip install -r requirements_test.txt
python -m pytest
```

`requirements_test.txt` pins `pytest-homeassistant-custom-component`, which brings the matching Home Assistant release.

## Translations

`strings.json` is the source. Copy it to `translations/en.json` after changing it; the tests use the copy.
