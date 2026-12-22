// Focus and scrolling helpers for the panel element. They take the elements
// they work on, so the tests can pass plain objects.

// What tells one control from another when the panel is redrawn.
const IDENTITY = ["action", "input", "id", "key", "ref", "tab", "anchor"];

/**
 * A selector that finds the same control after a redraw, from its data
 * attributes; null for an element that has no action or input.
 */
export function focusSelector(element) {
  const data = element && element.dataset;
  if (!data || !(data.action || data.input)) {
    return null;
  }
  return IDENTITY.filter((name) => data[name] !== undefined)
    .map((name) => `[data-${name}="${String(data[name]).replace(/["\\]/g, "\\$&")}"]`)
    .join("");
}

/** Keep Tab and Shift+Tab inside the dialog: from its last button to the first, and back. */
export function wrapFocus(event, dialog, active) {
  const buttons = [...dialog.querySelectorAll("button")];
  const first = buttons[0];
  const last = buttons[buttons.length - 1];
  if (event.shiftKey ? active === first || active === dialog : active === last) {
    event.preventDefault();
    (event.shiftKey ? last : first).focus();
  }
}

/**
 * The element that scrolls the panel: the nearest one around it that
 * scrolls, through shadow roots, else the page.
 */
export function scrollerOf(element) {
  let parent = element.parentNode || element.host;
  while (parent && parent !== document.body && parent !== document.documentElement) {
    if (parent instanceof Element && /auto|scroll/.test(getComputedStyle(parent).overflowY) && parent.scrollHeight > parent.clientHeight) {
      return parent;
    }
    parent = parent.parentNode || parent.host;
  }
  return document.scrollingElement || document.documentElement;
}
