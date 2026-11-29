// Settings: per Gitea instance, discovery (public repositories too), update interval, pre-releases,
// and repositories added by hand.

import { actionButton, escapeHtml } from "../lib/html.js";

function repositoryRows(instance) {
  if (instance.repositories.length === 0) {
    return '<p class="empty">No repositories added by hand.</p>';
  }
  const rows = instance.repositories.map(
    (repository) => `
      <li>
        <span>${escapeHtml(repository.owner)}/${escapeHtml(repository.name)}${
          repository.ref ? ` <code>${escapeHtml(repository.ref)}</code>` : ""
        }</span>
        ${actionButton("remove-repository", "Remove", {
          entry: instance.entry_id,
          owner: repository.owner,
          name: repository.name,
        }, "danger")}
      </li>`,
  );
  return `<ul class="repositories">${rows.join("")}</ul>`;
}

export function instanceSettings(instance) {
  const entry = escapeHtml(instance.entry_id);
  const checked = (value) => (value ? " checked" : "");
  return `
    <section class="card settings" data-entry="${entry}">
      <header class="settings-head">
        <h3>${escapeHtml(instance.instance)}</h3>
        ${instance.last_update_success ? "" : '<span class="badge warning">Last sync failed</span>'}
      </header>
      <p class="meta">${escapeHtml(instance.username)} @ ${escapeHtml(instance.url)}</p>
      <form class="options" data-action="save-settings" data-entry="${entry}">
        <label>Update interval (hours)
          <input type="number" name="update_interval" min="1" max="168" value="${escapeHtml(instance.update_interval)}">
        </label>
        <label class="check"><input type="checkbox" name="discovery"${checked(instance.discovery)}>
          Discover repositories</label>
        <label class="check"><input type="checkbox" name="include_public_repositories"${checked(instance.include_public_repositories)}>
          Include public repositories</label>
        <label class="check"><input type="checkbox" name="include_prereleases"${checked(instance.include_prereleases)}>
          Include pre-releases</label>
        <button type="submit" class="primary">Save</button>
      </form>
      <h4>Repositories added by hand</h4>
      ${repositoryRows(instance)}
      <form class="add-repository" data-action="add-repository" data-entry="${entry}">
        <input name="owner" placeholder="Owner" required>
        <input name="name" placeholder="Repository" required>
        <input name="ref" placeholder="Branch or tag (optional)">
        <button type="submit" class="secondary">Add</button>
      </form>
    </section>`;
}

export function settingsView(state) {
  const toolbar = `<div class="toolbar">${actionButton("refresh", "Refresh repository information", {}, "secondary")}</div>`;
  if (state.instances.length === 0) {
    return `${toolbar}<div class="empty-state"><p>No Gitea server is set up. Add one under Settings &gt; Devices &amp; services.</p></div>`;
  }
  return `${toolbar}${state.instances.map(instanceSettings).join("")}
    <p class="hint">Add another Gitea server under Settings &gt; Devices &amp; services &gt; Add integration.</p>`;
}
