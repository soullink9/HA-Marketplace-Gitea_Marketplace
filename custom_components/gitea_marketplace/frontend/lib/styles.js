// Panel styles. Colours and fonts come from Home Assistant's theme
// variables, so the panel follows the user's theme, light or dark.

export const styles = `
  :host {
    display: block;
    min-height: 100%;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
  }
  .top-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    height: var(--header-height, 56px);
    padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
  }
  .top-bar h1 { font-size: 20px; font-weight: 400; margin: 0; flex: 1; }
  nav.tabs { display: flex; gap: 4px; padding: 0 12px; border-bottom: 1px solid var(--divider-color); background: var(--card-background-color); overflow-x: auto; }
  nav.tabs button { border: none; background: none; color: var(--secondary-text-color); padding: 12px 16px; border-bottom: 2px solid transparent; border-radius: 0; }
  nav.tabs button.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  main { padding: 16px; max-width: 1100px; margin: 0 auto; box-sizing: border-box; }
  .message { padding: 12px 16px; border-radius: 8px; margin-bottom: 16px; }
  .message.error { background: var(--error-color); color: var(--text-primary-color, #fff); }
  .message.info { background: var(--secondary-background-color); }
  .search, .toolbar { display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }
  .search input { flex: 1; min-width: 200px; }
  input, select { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 8px; }
  button { font: inherit; cursor: pointer; border-radius: 6px; padding: 8px 14px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
  button.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.danger { color: var(--error-color); border-color: var(--error-color); }
  button:disabled { opacity: 0.5; cursor: default; }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
  .card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px); box-shadow: var(--ha-card-box-shadow, none); border: 1px solid var(--divider-color); padding: 16px; display: flex; flex-direction: column; gap: 8px; }
  .card header { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .card h3 { margin: 0; font-size: 16px; }
  .meta, .instance, .date, .version, .hint { color: var(--secondary-text-color); font-size: 13px; }
  .description { margin: 0; flex: 1; }
  .status { margin: 0; font-size: 14px; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
  .badges { display: flex; gap: 4px; }
  .badge { font-size: 12px; padding: 2px 8px; border-radius: 10px; background: var(--secondary-background-color); }
  .badge.installed { background: var(--success-color, #43a047); color: #fff; }
  .badge.update { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .badge.warning { background: var(--warning-color, #ffa600); color: #000; }
  .empty { color: var(--secondary-text-color); }
  .notes { white-space: pre-wrap; overflow-wrap: anywhere; background: var(--secondary-background-color); border-radius: 6px; padding: 8px 12px; font-size: 14px; max-height: 320px; overflow-y: auto; }
  .details dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; }
  .details dt { color: var(--secondary-text-color); }
  .details dd { margin: 0; }
  .version-picker { display: flex; gap: 8px; align-items: end; margin: 16px 0; flex-wrap: wrap; }
  .version-picker label { display: flex; flex-direction: column; gap: 4px; }
  ul.releases, ul.repositories { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 12px; }
  .release header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .release h4 { margin: 0; }
  ul.repositories li { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .settings form { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
  .settings label { display: flex; flex-direction: column; gap: 4px; }
  .settings label.check { flex-direction: row; align-items: center; }
  .dialog-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); display: flex; align-items: center; justify-content: center; z-index: 10; padding: 16px; }
  .dialog { background: var(--card-background-color); border-radius: 12px; padding: 24px; max-width: 520px; width: 100%; }
  .dialog h2 { margin-top: 0; }
  .warnings { color: var(--warning-color, #b26a00); padding-left: 20px; }
  .busy { opacity: 0.6; pointer-events: none; }
  a { color: var(--primary-color); }
`;
