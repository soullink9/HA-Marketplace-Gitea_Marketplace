// Panel styles. Colours and fonts come from Home Assistant's theme
// variables, so the panel follows the user's theme, light or dark.
// color-mix() tints are used for soft badge and notice backgrounds.

export const styles = `
  :host {
    --gm-radius: var(--ha-card-border-radius, 12px);
    --gm-gap: 16px;
    --gm-muted: var(--secondary-text-color);
    --gm-surface: var(--card-background-color, #fff);
    --gm-border: var(--divider-color, rgba(0, 0, 0, 0.12));
    --gm-ha-marketplace: #41bdf5;
    display: block;
    min-height: 100%;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif));
    -webkit-font-smoothing: antialiased;
  }

  /* Top bar and tabs ------------------------------------------------- */
  .top-bar {
    display: flex;
    align-items: center;
    gap: 12px;
    height: var(--header-height, 56px);
    padding: 0 16px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
  }
  .top-bar h1 { font-size: 20px; font-weight: 400; margin: 0; flex: 1; }
  .app-icon { width: 28px; height: 28px; border-radius: 6px; }
  nav.tabs {
    display: flex;
    gap: 4px;
    padding: 0 16px;
    border-bottom: 1px solid var(--gm-border);
    background: var(--gm-surface);
    overflow-x: auto;
  }
  /* The tabs and the last message stay in view while scrolling. */
  .sticky { position: sticky; top: 0; z-index: 2; }
  nav.tabs button {
    border: none;
    background: none;
    color: var(--gm-muted);
    padding: 14px 16px 12px;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    font-weight: 500;
    white-space: nowrap;
  }
  nav.tabs button:hover { color: var(--primary-text-color); background: none; }
  nav.tabs .short { display: none; }
  nav.tabs button.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  nav.tabs .count {
    display: inline-block;
    min-width: 18px;
    margin-left: 4px;
    padding: 0 6px;
    border-radius: 9px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-size: 12px;
    line-height: 18px;
    text-align: center;
  }

  main { padding: 24px 16px 48px; max-width: 1200px; margin: 0 auto; box-sizing: border-box; transition: opacity 0.15s; }
  .busy { opacity: 0.6; pointer-events: none; }
  a { color: var(--primary-color); text-decoration: none; }
  a:hover { text-decoration: underline; }
  code { font-family: var(--ha-font-family-code, ui-monospace, monospace); font-size: 0.92em; }

  /* Messages, notices and empty states ------------------------------- */
  .message { display: flex; align-items: center; gap: 12px; box-sizing: border-box; max-width: 1168px; margin: 12px auto 0; padding: 10px 16px; border-radius: var(--gm-radius); box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18); }
  #message { padding: 0 16px; }
  .message-text { flex: 1; min-width: 0; line-height: 1.45; overflow-wrap: anywhere; }
  .message button { flex: none; }
  .message button.dismiss { border: none; background: none; color: inherit; padding: 4px 8px; font-size: 18px; line-height: 1; }
  .message.error { background: var(--error-color); color: var(--text-primary-color, #fff); }
  .message.info { background: color-mix(in srgb, var(--primary-color) 12%, var(--gm-surface)); border: 1px solid color-mix(in srgb, var(--primary-color) 30%, transparent); }
  .notice { padding: 12px 16px; border-radius: var(--gm-radius); margin: 0 0 var(--gm-gap); }
  .notice p { margin: 0; line-height: 1.5; }
  .ha-marketplace-notice { background: color-mix(in srgb, var(--gm-ha-marketplace) 12%, var(--gm-surface)); border: 1px solid color-mix(in srgb, var(--gm-ha-marketplace) 40%, transparent); }
  .ha-marketplace-notice .subtle { margin-top: 8px; }
  .ha-marketplace-notice.update { border-width: 2px; border-color: var(--gm-ha-marketplace); }
  .ha-marketplace-notice .notice-actions { margin: 10px 0 0; justify-content: flex-start; }
  .setup-notice { background: color-mix(in srgb, var(--warning-color, #ffa600) 12%, var(--gm-surface)); border: 1px solid color-mix(in srgb, var(--warning-color, #ffa600) 40%, transparent); }
  .setup-notice pre { margin: 8px 0 0; background: var(--secondary-background-color); border-radius: 8px; padding: 10px 14px; overflow-x: auto; }
  .setup-notice code { font-size: 13px; }
  .empty, .hint { color: var(--gm-muted); }
  .empty-state {
    padding: 48px 16px;
    text-align: center;
    color: var(--gm-muted);
    border: 1px dashed var(--gm-border);
    border-radius: var(--gm-radius);
  }
  .empty-state p { margin: 0; }
  .empty-state button { margin-top: 16px; }

  /* While loading, and while an item is being changed ------------------- */
  .loading .icon, .loading .bar { background: var(--gm-border); animation: gm-pulse 1.4s ease-in-out infinite; }
  .loading .bar { display: block; width: 180px; max-width: 70%; height: 12px; margin: 4px 0; border-radius: 6px; }
  .loading .bar.short { width: 110px; max-width: 45%; height: 10px; }
  .working { display: inline-flex; align-items: center; gap: 8px; padding: 8px 4px; font-size: 14px; color: var(--gm-muted); white-space: nowrap; }
  .spinner { width: 16px; height: 16px; box-sizing: border-box; border: 2px solid var(--gm-border); border-top-color: var(--primary-color); border-radius: 50%; animation: gm-spin 0.8s linear infinite; }
  @keyframes gm-pulse { 50% { opacity: 0.45; } }
  @keyframes gm-spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) {
    .loading .icon, .loading .bar { animation: none; }
    .spinner { animation-duration: 3s; }
  }

  /* Controls ---------------------------------------------------------- */
  .toolbar { display: flex; gap: 8px; margin-bottom: var(--gm-gap); flex-wrap: wrap; }
  .toolbar input[type="search"] { flex: 1; min-width: 200px; }
  .toolbar button[disabled] { opacity: 0.6; cursor: progress; }
  input, select {
    font: inherit;
    color: var(--primary-text-color);
    background: var(--gm-surface);
    border: 1px solid var(--gm-border);
    border-radius: 8px;
    padding: 9px 12px;
  }
  input:focus, select:focus { outline: 2px solid color-mix(in srgb, var(--primary-color) 50%, transparent); outline-offset: 0; border-color: var(--primary-color); }
  button {
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    border-radius: 8px;
    padding: 8px 16px;
    border: 1px solid var(--gm-border);
    background: var(--gm-surface);
    color: var(--primary-text-color);
    transition: background 0.15s, border-color 0.15s, filter 0.15s;
  }
  button:hover { background: var(--secondary-background-color); }
  button.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.primary:hover { filter: brightness(1.08); }
  button.danger { color: var(--error-color); border-color: color-mix(in srgb, var(--error-color) 50%, transparent); }
  button.danger.filled { background: var(--error-color); border-color: var(--error-color); color: var(--text-primary-color, #fff); }
  button.link { border: none; background: none; padding: 0; color: var(--primary-color); font-weight: 400; }
  button.link.subtle { color: var(--gm-muted); font-size: 13px; text-decoration: underline; text-underline-offset: 2px; }
  button.link.subtle:hover { color: var(--primary-text-color); background: none; }
  button.back { align-self: flex-start; border: none; background: none; padding: 4px 0; margin-bottom: 12px; color: var(--gm-muted); }
  button.back:hover { color: var(--primary-color); background: none; }
  button:disabled { opacity: 0.5; cursor: default; }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }

  /* Lists: one compact row per integration or blueprint ------------------ */
  .list-section + .list-section { margin-top: 28px; }
  .section-count { font-size: 13px; font-weight: 500; color: var(--gm-muted); margin-left: 4px; }
  ul.rows {
    list-style: none;
    padding: 0;
    margin: 0;
    background: var(--gm-surface);
    border: 1px solid var(--gm-border);
    border-radius: var(--gm-radius);
    overflow: hidden;
  }
  .row { display: flex; align-items: center; gap: 12px; padding: 10px 16px; min-width: 0; }
  .row + .row { border-top: 1px solid var(--gm-border); }
  .row[data-open] { cursor: pointer; }
  .row:not(.loading-row):hover { background: color-mix(in srgb, var(--primary-color) 4%, var(--gm-surface)); }
  .row-text { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .row-name { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row-managed { display: flex; font-size: 13px; color: var(--gm-muted); overflow: hidden; white-space: nowrap; }
  .row-source, .source-pick .row-managed { overflow: hidden; text-overflow: ellipsis; }
  .source-pick .row-managed { display: block; }
  .row-version { flex: none; white-space: pre; }
  .row .actions { flex: none; margin-left: 0; flex-wrap: nowrap; }
  .ha-marketplace ul.rows { border-color: color-mix(in srgb, var(--gm-ha-marketplace) 40%, var(--gm-border)); }

  /* Cards (details page) ---------------------------------------------- */
  .card {
    background: var(--gm-surface);
    border-radius: var(--gm-radius);
    box-shadow: var(--ha-card-box-shadow, none);
    border: 1px solid var(--gm-border);
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    box-sizing: border-box;
    min-width: 0;
    transition: box-shadow 0.15s, border-color 0.15s;
  }
  .card h3 { margin: 0; font-size: 16px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .meta { margin: 2px 0 0; color: var(--gm-muted); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .instance, .date, .version, .downloads { color: var(--gm-muted); font-size: 13px; }
  .description { margin: 0; flex: 1; line-height: 1.45; color: var(--primary-text-color); }
  .hint { margin: 0; font-size: 13px; }
  .status { margin: 0; font-size: 14px; color: var(--gm-muted); }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; margin-left: auto; }

  /* Icons --------------------------------------------------------------- */
  .icon {
    flex: none;
    width: 44px;
    height: 44px;
    border-radius: 10px;
    object-fit: contain;
    background: var(--secondary-background-color);
  }
  .icon.placeholder {
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    font-weight: 500;
    color: #fff;
    background: hsl(var(--hue, 210) 45% 48%);
  }
  .icon.blueprint-icon { background: var(--primary-color); }
  .icon.small { width: 32px; height: 32px; border-radius: 8px; font-size: 15px; }
  .icon.large { width: 72px; height: 72px; border-radius: 16px; font-size: 32px; }

  /* Badges -------------------------------------------------------------- */
  .badges { display: flex; gap: 6px; flex-wrap: wrap; }
  .badge {
    font-size: 12px;
    font-weight: 500;
    line-height: 20px;
    padding: 0 10px;
    border-radius: 10px;
    background: var(--secondary-background-color);
    color: var(--primary-text-color);
  }
  .badge.installed { background: color-mix(in srgb, var(--success-color, #43a047) 18%, var(--gm-surface)); color: var(--success-color, #2e7d32); }
  .badge.update { background: color-mix(in srgb, var(--primary-color) 18%, var(--gm-surface)); color: var(--primary-color); }
  .badge.warning { background: color-mix(in srgb, var(--warning-color, #ffa600) 22%, var(--gm-surface)); color: var(--primary-text-color); }
  .badge.ha-marketplace { background: color-mix(in srgb, var(--gm-ha-marketplace) 20%, var(--gm-surface)); color: var(--primary-text-color); }

  /* Details --------------------------------------------------------------- */
  .details { display: flex; flex-direction: column; }
  .details > .card { margin-bottom: var(--gm-gap); }
  .hero { flex-direction: row; align-items: flex-start; gap: 16px; flex-wrap: wrap; padding: 20px; }
  /* The text keeps a readable width: buttons that don't fit next to it go below.
     88px is the icon and its gap, so the text never drops below the icon. */
  .hero .title { min-width: 0; flex: 1 1 min(480px, 100% - 88px); }
  .hero .actions { justify-content: flex-start; margin-left: 0; }
  .hero h2 { margin: 0 0 4px; font-size: 24px; font-weight: 400; }
  .hero .description { margin-bottom: 8px; color: var(--gm-muted); }
  .status-line { margin: 10px 0 0; font-weight: 500; }
  .summary { margin: 2px 0 0; font-size: 14px; color: var(--gm-muted); }
  .links { display: flex; gap: 16px; flex-wrap: wrap; margin: 8px 0 0; font-size: 14px; }
  .facts summary, .readme > summary { cursor: pointer; font-weight: 500; }
  .facts summary:focus-visible, .readme > summary:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 4px; border-radius: 4px; }
  .facts[open] summary, .readme[open] > summary { margin-bottom: 12px; }
  .details > .card.facts, .details > .card.readme { display: block; margin-top: var(--gm-gap); }
  .details > .card.readme + .card.facts { margin-top: 0; }
  .readme-retry { margin-top: 12px; }
  .facts dl { display: grid; grid-template-columns: max-content 1fr; gap: 8px 24px; margin: 0; }
  .facts dt { color: var(--gm-muted); }
  .facts dd { margin: 0; overflow-wrap: anywhere; }
  .section-title { margin: 8px 0 12px; font-size: 18px; font-weight: 500; }
  .sources-hint { margin: 0 0 8px; }
  .source-pick {
    flex: 1;
    min-width: 0;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .source-pick:hover .row-name { color: var(--primary-color); }
  .row.source.selected { box-shadow: inset 4px 0 0 var(--primary-color); background: var(--secondary-background-color, rgba(0, 0, 0, 0.03)); }
  .badge.shown { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .rows.sources { margin-bottom: 16px; }
  .group-title {
    margin: 24px 0 4px;
    padding-bottom: 4px;
    border-bottom: 1px solid var(--divider-color);
    font-size: 20px;
    font-weight: 500;
  }
  .group-title:first-of-type { margin-top: 8px; }
  .release-picker { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
  .release-picker label { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--gm-muted); }
  .release-picker select { min-width: 220px; max-width: 100%; }
  .release header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .release h4 { margin: 0; font-size: 16px; font-weight: 500; }
  .release .spacer { flex: 1; }
  .notes { overflow-wrap: anywhere; font-size: 14px; line-height: 1.55; margin: 0; }
  .notes.empty { color: var(--gm-muted); }
  /* Blueprint descriptions sit on the page, not in a release card. */
  .details > .notes { background: var(--gm-surface); border: 1px solid var(--gm-border); border-radius: var(--gm-radius); padding: 16px; }
  /* Release notes and blueprint descriptions are Markdown (lib/markdown.js). */
  .markdown > :first-child { margin-top: 0; }
  .markdown > :last-child { margin-bottom: 0; }
  .markdown p, .markdown ul, .markdown ol, .markdown blockquote, .markdown pre, .markdown .table { margin: 0 0 10px; }
  .markdown h4, .markdown h5, .markdown h6 { margin: 18px 0 6px; font-weight: 500; line-height: 1.3; }
  .markdown h4 { font-size: 18px; }
  .markdown h5 { font-size: 16px; }
  .markdown h6 { font-size: 14px; }
  .markdown ul, .markdown ol { padding-left: 22px; }
  .markdown li + li { margin-top: 3px; }
  .markdown li > ul, .markdown li > ol { margin: 3px 0 0; }
  .markdown li.task { list-style: none; margin-left: -20px; }
  .markdown li.task input { margin: 0 4px 0 0; padding: 0; vertical-align: middle; }
  .markdown a { color: var(--primary-color); }
  .markdown code { font-family: var(--code-font-family, ui-monospace, monospace); font-size: 0.9em; background: var(--secondary-background-color); border-radius: 4px; padding: 1px 5px; }
  .markdown pre { background: var(--secondary-background-color); border-radius: 8px; padding: 10px 14px; overflow-x: auto; }
  .markdown pre code { background: none; padding: 0; font-size: 13px; }
  .markdown blockquote { border-left: 3px solid var(--gm-border); padding-left: 12px; color: var(--gm-muted); }
  .markdown hr { border: 0; border-top: 1px solid var(--gm-border); margin: 14px 0; }
  .markdown .table { overflow-x: auto; }
  .markdown table { border-collapse: collapse; font-size: 13px; }
  .markdown th, .markdown td { border: 1px solid var(--gm-border); padding: 5px 10px; text-align: left; }
  .markdown th { font-weight: 500; background: var(--secondary-background-color); }
  .markdown img { max-width: 100%; height: auto; vertical-align: middle; }
  .markdown dd { margin: 0 0 6px 22px; }
  .markdown details { margin: 0 0 10px; }
  .markdown summary { cursor: pointer; }
  .markdown kbd { border: 1px solid var(--gm-border); border-radius: 4px; padding: 1px 5px; font-size: 0.85em; }
  /* A link to a heading stops below the tabs, which stay in view. */
  .markdown [id] { scroll-margin-top: 72px; }

  /* Dialog --------------------------------------------------------------- */
  .dialog-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); display: flex; align-items: center; justify-content: center; z-index: 10; padding: 16px; }
  .dialog { background: var(--gm-surface); border-radius: 16px; padding: 24px; max-width: 540px; width: 100%; box-shadow: 0 12px 40px rgba(0, 0, 0, 0.3); max-height: calc(100vh - 32px); overflow-y: auto; box-sizing: border-box; }
  .dialog:focus { outline: none; }
  .dialog h2 { margin: 0 0 12px; font-size: 20px; font-weight: 500; }
  .dialog p { line-height: 1.5; }
  .dialog.danger h2 { color: var(--error-color); }
  .warnings {
    margin: 12px 0;
    padding: 12px 12px 12px 32px;
    border-radius: 8px;
    background: color-mix(in srgb, var(--warning-color, #ffa600) 14%, var(--gm-surface));
    line-height: 1.45;
  }
  .warnings li + li { margin-top: 6px; }
  .dialog-actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 20px; }

  @media (max-width: 600px) {
    main { padding: 16px 12px 32px; }
    #message { padding: 0 12px; }
    .message { flex-wrap: wrap; }
    .message-text { flex-basis: 70%; }
    /* All four tabs fit, each with its count. */
    nav.tabs { gap: 0; padding: 0 4px; }
    nav.tabs button { flex: 1 1 auto; padding: 14px 4px 12px; font-size: 13px; }
    nav.tabs .wide { display: none; }
    nav.tabs .short { display: inline; }
    nav.tabs .count { min-width: 16px; margin-left: 0; padding: 0 4px; font-size: 11px; line-height: 16px; }
    .row { padding: 10px 12px; }
    .row-name { white-space: normal; overflow-wrap: anywhere; }
    /* The version on offer gets its own line, and Details is an arrow. */
    .row-managed { display: block; }
    .row-source, .row-version { display: block; }
    .row-version { white-space: normal; }
    .row-version .separator { display: none; }
    .row button[data-action$="details"] { border: none; background: none; padding: 4px 8px; font-size: 0; }
    .row button[data-action$="details"]::after { content: "›"; font-size: 24px; line-height: 1; color: var(--gm-muted); }
    .facts dl { grid-template-columns: 1fr; gap: 2px; }
    .facts dd { margin-bottom: 8px; }
  }
`;
