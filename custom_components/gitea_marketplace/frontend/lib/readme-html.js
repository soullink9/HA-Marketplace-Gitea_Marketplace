// The HTML that READMEs use next to Markdown (a centred logo, <details>,
// tables), made safe.
//
// Nothing of the author's HTML is passed on as it is. A tag on the list
// below is written anew, with only the few attributes named here and their
// values checked; a tag that browsers know but the panel doesn't want
// (<iframe>, <video>) is left out; anything else in angle brackets, such as
// <your-token>, is text. So no script, style, class, event handler or
// address gets into the page except through the readme object (lib/readme.js),
// which makes the links and the images.

import { escapeHtml } from "./html.js";

const TAG = /^<(\/?)([a-z][a-z0-9-]*)((?:\s+[a-z_:@][\w:.@-]*(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*\/?>/i;
const ATTRIBUTE = /([a-z_:@][\w:.@-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/gi;
const ENTITY = /^&(?:#\d{1,7}|#x[\da-f]{1,6}|[a-z][a-z\d]{1,31});/i;
// No tag is longer than this, so a stray "<" is never searched to the end of the text.
const MAX_TAG_LENGTH = 4096;

const ALLOWED = new Set([
  "b", "strong", "i", "em", "u", "s", "del", "ins", "mark", "small", "kbd", "samp", "var", "q", "sub", "sup", "code",
  "p", "div", "span", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "ul", "ol", "li", "dl", "dt", "dd",
  "table", "caption", "thead", "tbody", "tfoot", "tr", "td", "th", "details", "summary", "figure", "figcaption",
]);
const LEFT_OUT = new Set([
  "script", "style", "iframe", "object", "embed", "video", "audio", "source", "track", "picture", "svg", "path", "g",
  "math", "form", "input", "button", "select", "option", "textarea", "label", "link", "meta", "base", "font", "section",
  "article", "header", "footer", "nav", "main", "aside", "html", "head", "body", "title", "noscript", "template",
]);

// A line that starts with one of these starts a block of HTML, which runs to
// the next blank line; Markdown inside it is not read, as on GitHub.
const BLOCK = /^ {0,3}<\/?(?:p|div|center|h[1-6]|pre|blockquote|ul|ol|li|dl|dt|dd|table|caption|thead|tbody|tfoot|tr|td|th|details|summary|figure|figcaption|picture|section|article|header|footer|nav|main|aside|hr|iframe|video)(?=[\s/>]|$)/i;

/** Does this line start a block of HTML? */
export function startsHtmlBlock(line) {
  return BLOCK.test(line);
}

const DECODED = { amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" };

/** The attributes of a tag, names in lower case, as { name: value }. */
function attributesOf(text) {
  const attributes = {};
  for (const [, name, double, single, bare] of text.matchAll(ATTRIBUTE)) {
    const value = double ?? single ?? bare ?? "";
    attributes[name.toLowerCase()] = value.replace(/&(amp|lt|gt|quot|#39);/g, (_, entity) => DECODED[entity]);
  }
  return attributes;
}

function alignment(value) {
  const align = (value || "").toLowerCase();
  return ["left", "center", "right"].includes(align) ? ` style="text-align: ${align}"` : "";
}

/** The attributes kept on an ordinary tag. */
function keptAttributes(tag, attributes, readme) {
  let kept = alignment(attributes.align);
  if (attributes.id) {
    kept += ` id="${escapeHtml(readme.elementId(attributes.id))}"`;
  }
  if (tag === "td" || tag === "th") {
    for (const span of ["colspan", "rowspan"]) {
      if (/^\d{1,2}$/.test(attributes[span] || "")) {
        kept += ` ${span}="${attributes[span]}"`;
      }
    }
  }
  if (tag === "details" && "open" in attributes) {
    kept += " open";
  }
  return kept;
}

/** An <a>: a link, or the target of one (<a name="install"></a>). */
function anchorTag(closing, attributes, readme, inLink) {
  if (closing) {
    const open = readme.anchorOpen;
    readme.anchorOpen = false;
    return open ? "</a>" : "";
  }
  const target = attributes.id || attributes.name;
  const marker = target ? `<span id="${escapeHtml(readme.elementId(target))}"></span>` : "";
  const link = attributes.href && !inLink && !readme.anchorOpen ? readme.openLink(attributes.href) : "";
  readme.anchorOpen = readme.anchorOpen || Boolean(link);
  return marker + link;
}

/**
 * The tag or entity at the start of text, as { html, length }; null when
 * there is none, so the character is just text.
 */
export function htmlAt(text, readme, inLink = false) {
  if (text[0] === "&") {
    const entity = text.slice(0, 40).match(ENTITY);
    return entity ? { html: entity[0], length: entity[0].length } : null;
  }
  const match = text.slice(0, MAX_TAG_LENGTH).match(TAG);
  if (!match) {
    return null;
  }
  const closing = match[1] === "/";
  const tag = match[2].toLowerCase();
  const attributes = attributesOf(match[3]);
  const made = (html) => ({ html, length: match[0].length });
  if (tag === "a") {
    return made(anchorTag(closing, attributes, readme, inLink));
  }
  if (tag === "img") {
    return made(readme.image(attributes.src || "", attributes.alt || "", attributes, inLink || readme.anchorOpen));
  }
  if (tag === "br" || tag === "hr") {
    return made(`<${tag}>`);
  }
  if (tag === "center") {
    return made(closing ? "</div>" : `<div${alignment("center")}>`);
  }
  if (LEFT_OUT.has(tag)) {
    return made("");
  }
  if (!ALLOWED.has(tag)) {
    return null;
  }
  // Headings sit under the panel's own, as in Markdown: h1 is the panel's h4.
  const name = /^h[1-6]$/.test(tag) ? `h${Math.min(Number(tag[1]) + 3, 6)}` : tag;
  return made(closing ? `</${name}>` : `<${name}${keptAttributes(tag, attributes, readme)}>`);
}

/** A block of HTML: its tags made safe, everything else as text. */
export function htmlBlock(text, readme) {
  let out = "";
  let index = 0;
  while (index < text.length) {
    const character = text[index];
    const found = character === "<" || character === "&" ? htmlAt(text.slice(index), readme) : null;
    out += found ? found.html : escapeHtml(character);
    index += found ? found.length : 1;
  }
  return out;
}
