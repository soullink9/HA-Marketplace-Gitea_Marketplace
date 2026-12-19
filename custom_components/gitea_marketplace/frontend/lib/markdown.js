// A small, safe Markdown renderer for release notes and blueprint
// descriptions, written for this panel (no npm packages).
//
// It covers what release notes use: headings, paragraphs, line breaks,
// bullet, numbered and task lists (nested), quotes, code blocks and code,
// bold, italic, strikethrough, links, bare links, tables and rules. It
// follows GitHub, where a single line break in a release is a line break.
//
// The text is third-party, so nothing in it ever becomes HTML of its own:
// every character is escaped, raw HTML is shown as text (HTML comments are
// dropped), links are made only for http and https addresses, and images
// become links instead of being loaded (the page fetches nothing it did not
// ask for).

import { escapeHtml, safeUrl } from "./html.js";

const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)[^`]*$/;
const HEADING = /^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$/;
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const QUOTE = /^ {0,3}> ?(.*)$/;
const LIST_ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*)|[ \t]*)$/;
const TABLE_DELIMITER = /^ {0,3}\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;
const BARE_URL = /^https?:\/\/[^\s<]+/;
const PUNCTUATION = /[!-/:-@[-`{-~]/;

/** Markdown text to HTML. Empty text gives "". */
export function renderMarkdown(text) {
  if (!text) {
    return "";
  }
  const source = String(text)
    .replace(/\r\n?/g, "\n")
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/\t/g, "    ");
  return blocks(source.split("\n"), false);
}

function isBlank(line) {
  return line.trim() === "";
}

function indentOf(line) {
  return line.length - line.trimStart().length;
}

/** Does this line start a block that ends a paragraph? */
function startsBlock(line) {
  return FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line) || LIST_ITEM.test(line);
}

/**
 * Render a list of lines as blocks. In a tight list item, paragraphs are
 * not wrapped in <p>, so items keep the spacing of a list.
 */
function blocks(lines, tight) {
  const out = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (isBlank(line)) {
      index += 1;
      continue;
    }

    const fence = line.match(FENCE);
    if (fence) {
      const marker = fence[1];
      const code = [];
      index += 1;
      while (index < lines.length) {
        const closing = lines[index].trim();
        if (closing.startsWith(marker[0].repeat(marker.length)) && closing.replace(new RegExp(`\\${marker[0]}`, "g"), "") === "") {
          index += 1;
          break;
        }
        code.push(lines[index]);
        index += 1;
      }
      out.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
      continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      // Notes sit under the panel's own headings: # is the panel's h4.
      const level = Math.min(heading[1].length + 3, 6);
      out.push(`<h${level}>${inline(heading[2] || "")}</h${level}>`);
      index += 1;
      continue;
    }

    if (RULE.test(line)) {
      out.push("<hr>");
      index += 1;
      continue;
    }

    if (QUOTE.test(line)) {
      const quoted = [];
      while (index < lines.length && QUOTE.test(lines[index])) {
        quoted.push(lines[index].match(QUOTE)[1]);
        index += 1;
      }
      out.push(`<blockquote>${blocks(quoted, false)}</blockquote>`);
      continue;
    }

    if (LIST_ITEM.test(line)) {
      index = list(lines, index, out);
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && TABLE_DELIMITER.test(lines[index + 1])) {
      index = table(lines, index, out);
      continue;
    }

    // A paragraph: up to a blank line or the start of another block.
    const paragraph = [line.trim()];
    index += 1;
    while (index < lines.length && !isBlank(lines[index]) && !startsBlock(lines[index])) {
      paragraph.push(lines[index].trim());
      index += 1;
    }
    const content = paragraph.map((part) => inline(part.replace(/\\$/, ""))).join("<br>");
    out.push(tight ? content : `<p>${content}</p>`);
  }
  return out.join("");
}

/** A bullet or numbered list starting at lines[start]; returns the next index. */
function list(lines, start, out) {
  const first = lines[start].match(LIST_ITEM);
  const baseIndent = first[1].length;
  const ordered = /\d/.test(first[2]);
  const items = [];
  let loose = false;
  let index = start;

  while (index < lines.length) {
    const match = lines[index].match(LIST_ITEM);
    if (!match || match[1].length !== baseIndent || /\d/.test(match[2]) !== ordered) {
      break;
    }
    const contentIndent = baseIndent + match[2].length + 1;
    const body = [match[3] || ""];
    index += 1;
    let blankInside = false;
    while (index < lines.length) {
      const next = lines[index];
      if (isBlank(next)) {
        // A blank line ends the item unless what follows is indented into it.
        let ahead = index + 1;
        while (ahead < lines.length && isBlank(lines[ahead])) {
          ahead += 1;
        }
        if (ahead < lines.length && indentOf(lines[ahead]) > baseIndent) {
          blankInside = true;
          body.push("");
          index += 1;
          continue;
        }
        break;
      }
      const indent = indentOf(next);
      if (indent > baseIndent) {
        body.push(next.slice(Math.min(indent, contentIndent)));
      } else if (!startsBlock(next) && !body[body.length - 1].match(/^\s*$/)) {
        // A lazy continuation of the item's text.
        body.push(next.trim());
      } else {
        break;
      }
      index += 1;
    }
    // A blank line between two items makes the list loose (spaced out).
    if (index < lines.length && isBlank(lines[index])) {
      let ahead = index;
      while (ahead < lines.length && isBlank(lines[ahead])) {
        ahead += 1;
      }
      const after = ahead < lines.length ? lines[ahead].match(LIST_ITEM) : null;
      if (after && after[1].length === baseIndent && /\d/.test(after[2]) === ordered) {
        loose = true;
        index = ahead;
      }
    }
    items.push({ body, blankInside });
  }

  const rendered = items.map(({ body, blankInside }) => {
    let checkbox = "";
    const task = body[0].match(/^\[([ xX])\][ \t]+(.*)$/);
    if (task) {
      const done = task[1] !== " ";
      checkbox = `<input type="checkbox" disabled${done ? " checked" : ""}> `;
      body[0] = task[2];
    }
    return `<li${task ? ' class="task"' : ""}>${checkbox}${blocks(body, !(loose || blankInside))}</li>`;
  });
  const startNumber = ordered ? parseInt(first[2], 10) : 1;
  const tag = ordered ? "ol" : "ul";
  const startAttribute = ordered && startNumber !== 1 ? ` start="${startNumber}"` : "";
  out.push(`<${tag}${startAttribute}>${rendered.join("")}</${tag}>`);
  return index;
}

function tableCells(line) {
  let row = line.trim();
  if (row.startsWith("|")) {
    row = row.slice(1);
  }
  if (row.endsWith("|") && !row.endsWith("\\|")) {
    row = row.slice(0, -1);
  }
  return row.split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

/** A pipe table starting at lines[start]; returns the next index. */
function table(lines, start, out) {
  const header = tableCells(lines[start]);
  const aligns = tableCells(lines[start + 1]).map((cell) => {
    if (cell.startsWith(":") && cell.endsWith(":")) {
      return "center";
    }
    if (cell.endsWith(":")) {
      return "right";
    }
    return cell.startsWith(":") ? "left" : "";
  });
  const cell = (tag, text, column) => {
    const align = aligns[column] ? ` style="text-align: ${aligns[column]}"` : "";
    return `<${tag}${align}>${inline(text || "")}</${tag}>`;
  };
  const head = header.map((text, column) => cell("th", text, column)).join("");
  const rows = [];
  let index = start + 2;
  while (index < lines.length && !isBlank(lines[index]) && lines[index].includes("|")) {
    const cells = tableCells(lines[index]);
    rows.push(`<tr>${header.map((_, column) => cell("td", cells[column], column)).join("")}</tr>`);
    index += 1;
  }
  out.push(`<div class="table"><table><thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`);
  return index;
}

/** Where the bracket that opens at text[open] closes, or -1. */
function closingBracket(text, open) {
  let depth = 0;
  for (let index = open; index < text.length; index += 1) {
    const character = text[index];
    if (character === "\\") {
      index += 1;
    } else if (character === "[") {
      depth += 1;
    } else if (character === "]") {
      depth -= 1;
      if (depth === 0) {
        return index;
      }
    }
  }
  return -1;
}

/** The "(url "title")" after a link's text, or null. */
function linkTarget(text, at) {
  if (text[at] !== "(") {
    return null;
  }
  const match = text.slice(at).match(/^\(\s*<?([^\s()<>]*(?:\([^\s()]*\)[^\s()<>]*)*)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)/);
  return match ? { url: match[1], length: match[0].length } : null;
}

/** Text with emphasis, code and links, as HTML. Links inside links are not made. */
export function inline(text, inLink = false) {
  let out = "";
  let index = 0;
  while (index < text.length) {
    const character = text[index];
    const rest = text.slice(index);

    if (character === "\\" && index + 1 < text.length && PUNCTUATION.test(text[index + 1])) {
      out += escapeHtml(text[index + 1]);
      index += 2;
      continue;
    }

    if (character === "`") {
      const ticks = rest.match(/^`+/)[0];
      const end = text.indexOf(ticks, index + ticks.length);
      if (end !== -1) {
        let code = text.slice(index + ticks.length, end);
        if (code.length > 2 && code.startsWith(" ") && code.endsWith(" ")) {
          code = code.slice(1, -1);
        }
        out += `<code>${escapeHtml(code)}</code>`;
        index = end + ticks.length;
        continue;
      }
      out += escapeHtml(ticks);
      index += ticks.length;
      continue;
    }

    // ![alt](url): a link to the image, never the image itself.
    const image = character === "!" && text[index + 1] === "[";
    if ((character === "[" || image) && !inLink) {
      const open = image ? index + 1 : index;
      const close = closingBracket(text, open);
      const target = close === -1 ? null : linkTarget(text, close + 1);
      if (target) {
        const label = text.slice(open + 1, close);
        const href = safeUrl(target.url);
        const content = image ? escapeHtml(label || "image") : inline(label, true);
        out += href
          ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${content}</a>`
          : content;
        index = close + 1 + target.length;
        continue;
      }
    }

    if (character === "<") {
      const autolink = rest.match(/^<(https?:\/\/[^\s<>]+)>/);
      if (autolink && !inLink && safeUrl(autolink[1])) {
        out += linkHtml(autolink[1]);
        index += autolink[0].length;
        continue;
      }
    }

    if (character === "h" && !inLink && (index === 0 || /[\s(*_~]/.test(text[index - 1]))) {
      const bare = rest.match(BARE_URL);
      if (bare) {
        let url = bare[0].replace(/[.,:;!?'"*_~]+$/, "");
        // Keep a closing bracket only when the link opened one.
        while (url.endsWith(")") && (url.match(/\(/g) || []).length < (url.match(/\)/g) || []).length) {
          url = url.slice(0, -1);
        }
        if (safeUrl(url)) {
          out += linkHtml(url);
          index += url.length;
          continue;
        }
      }
    }

    if (character === "*" || character === "_" || character === "~") {
      const emphasis = emphasisAt(text, index);
      if (emphasis) {
        out += `<${emphasis.tag}>${inline(emphasis.inner, inLink)}</${emphasis.tag}>`;
        index = emphasis.end;
        continue;
      }
    }

    out += escapeHtml(character);
    index += 1;
  }
  return out;
}

function linkHtml(url) {
  return `<a href="${escapeHtml(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(url)}</a>`;
}

/**
 * **strong**, __strong__, *em*, _em_ or ~~struck~~ starting at text[index],
 * or null. An underscore inside a word (snake_case) is not emphasis.
 */
function emphasisAt(text, index) {
  const character = text[index];
  const before = index > 0 ? text[index - 1] : " ";
  if (character === "_" && /\w/.test(before)) {
    return null;
  }
  const double = text[index + 1] === character;
  if (character === "~" && !double) {
    return null;
  }
  const marker = double ? character + character : character;
  const innerStart = index + marker.length;
  if (innerStart >= text.length || /\s/.test(text[innerStart])) {
    return null;
  }
  let search = innerStart;
  while (search < text.length) {
    const end = text.indexOf(marker, search);
    if (end === -1) {
      return null;
    }
    const after = text[end + marker.length];
    const inner = text.slice(innerStart, end);
    const closesHere = inner.length > 0
      && !/\s/.test(text[end - 1])
      // A single * or _ must not be half of a ** or __.
      && (double || after !== character)
      && !(character === "_" && after !== undefined && /\w/.test(after));
    if (closesHere && !(text[end - 1] === "\\")) {
      return { tag: character === "~" ? "del" : double ? "strong" : "em", inner, end: end + marker.length };
    }
    search = end + 1;
  }
  return null;
}
