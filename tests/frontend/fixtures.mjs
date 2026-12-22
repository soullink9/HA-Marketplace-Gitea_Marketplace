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
    ha_marketplace_managed: false,
    ha_marketplace_repository: null,
    ha_marketplace_version: null,
    ha_marketplace_update_available: false,
    ha_marketplace_latest_version: null,
    ha_marketplace_url: null,
    ha_marketplace_newer_source: null,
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

export const HA_MARKETPLACE_MANAGED = integration({
  id: "gitea.example.com/owner/marketplace_thing#marketplace_thing",
  domain: "marketplace_thing",
  name: "Marketplace Thing",
  description: "Installed by the Home Assistant Marketplace",
  repository: "owner/marketplace_thing",
  existing_unmanaged: true,
  ha_marketplace_managed: true,
  ha_marketplace_repository: "someone/marketplace_thing",
  ha_marketplace_version: "0.9.0",
  ha_marketplace_url: "/marketplace/repository/123",
});

// The same, with an update waiting in the Home Assistant Marketplace.
export const HA_MARKETPLACE_UPDATE = {
  ...HA_MARKETPLACE_MANAGED,
  ha_marketplace_update_available: true,
  ha_marketplace_latest_version: "1.0.0",
};

// The same, but its Gitea repository is ahead of the Home Assistant Marketplace.
export const HA_MARKETPLACE_BEHIND = {
  ...HA_MARKETPLACE_MANAGED,
  ha_marketplace_newer_source: {
    id: HA_MARKETPLACE_MANAGED.id,
    instance: "gitea.example.com",
    repository: "owner/marketplace_thing",
    version: "1.3.0",
    same_repository: false,
  },
};

// Shared helpers for the view tests.

export const ALL = [integration(), INSTALLED, UP_TO_DATE];

export function state(overrides = {}) {
  return {
    integrations: ALL,
    details: {},
    search: "",
    ...overrides,
  };
}

export function count(html, text) {
  return html.split(text).length - 1;
}

/** The words of some HTML without its tags, as a person reads them. */
export function textOf(html) {
  return html.replace(/<[^>]*>/g, "");
}

export function blueprint(overrides = {}) {
  return {
    key: "automation/soullink9/motion_light.yaml",
    name: "Motion Light",
    domain: "automation",
    path: "soullink9/motion_light.yaml",
    source_url: "https://github.com/soullink9/blueprints/blob/main/motion_light.yaml",
    source_owner: "soullink9",
    source_site: "GitHub",
    installed_version: "1.0.0",
    available_version: "1.0.0",
    update_available: false,
    notes: "",
    problem: null,
    ...overrides,
  };
}

/** A blueprint found next to a followed one, not installed yet (gitea_marketplace/blueprints "available"). */
export function availableBlueprint(overrides = {}) {
  return {
    source_url: "https://github.com/soullink9/blueprints/blob/main/blueprints/door/door.yaml",
    name: "Door Alert",
    domain: "automation",
    repository: "soullink9/blueprints",
    path: "blueprints/door/door.yaml",
    target_path: "soullink9/door.yaml",
    source_owner: "soullink9",
    source_site: "GitHub",
    version: "2.0.0",
    description: "Tells you when a <door> opens.",
    icon: null,
    ...overrides,
  };
}
