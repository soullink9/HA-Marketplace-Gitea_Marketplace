// Integration rows and details as the WebSocket API returns them.

export function integration(overrides = {}) {
  return {
    id: "gitea.example.com/owner/example#example",
    domain: "example",
    name: "Example",
    description: "An example integration",
    repository: "owner/example",
    repository_name: "example",
    repository_url: "https://gitea.example.com/owner/example",
    instance: "gitea.example.com",
    installed: false,
    installed_version: null,
    installed_ref: null,
    development: false,
    available_version: "1.3.0",
    available_ref: "v1.3.0",
    available_development: false,
    latest_release_date: "2026-11-20T00:00:00Z",
    update_available: false,
    existing_unmanaged: false,
    managed_from: null,
    hacs_managed: false,
    hacs_repository: null,
    hacs_version: null,
    reachable: true,
    ...overrides,
  };
}

export function details(overrides = {}) {
  return {
    ...integration(),
    documentation: "https://example.com/docs",
    default_branch: "main",
    releases: [
      {
        tag: "v1.3.0",
        version: "1.3.0",
        name: "v1.3.0",
        body: "Fixed sensor availability\n- second line",
        url: "https://gitea.example.com/owner/example/releases/tag/v1.3.0",
        published_at: "2026-11-20T00:00:00Z",
        prerelease: false,
        is_release: true,
      },
      {
        tag: "v1.4.0b1",
        version: "1.4.0b1",
        name: "Beta",
        body: "",
        url: "https://gitea.example.com/owner/example/releases/tag/v1.4.0b1",
        published_at: "2026-11-25T00:00:00Z",
        prerelease: true,
        is_release: true,
      },
    ],
    tags: ["v1.0.0"],
    config_entries: 0,
    homeassistant: null,
    ...overrides,
  };
}

export const INSTALLED = integration({
  id: "gitea.example.com/owner/weather#weather",
  domain: "weather_station",
  name: "Weather Station",
  description: "Local weather",
  repository: "owner/weather",
  installed: true,
  installed_version: "1.0.0",
  installed_ref: "v1.0.0",
  available_version: "1.1.0",
  available_ref: "v1.1.0",
  update_available: true,
});

export const UP_TO_DATE = integration({
  id: "gitea.example.com/team/lights#lights",
  domain: "lights",
  name: "Lights",
  description: "Light control",
  repository: "team/lights",
  installed: true,
  installed_version: "2.0.0",
  installed_ref: "2.0.0",
  available_version: "2.0.0",
  available_ref: "2.0.0",
});

export const HACS_MANAGED = integration({
  id: "gitea.example.com/owner/hacs_thing#hacs_thing",
  domain: "hacs_thing",
  name: "HACS Thing",
  description: "Installed by HACS",
  repository: "owner/hacs_thing",
  existing_unmanaged: true,
  hacs_managed: true,
  hacs_repository: "someone/hacs_thing",
  hacs_version: "0.9.0",
});
