// A small, safe Markdown renderer for release notes, blueprint descriptions
// and READMEs, written for this panel (no npm packages).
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
//
// A README is a file rather than a comment, and is shown the way Gitea and
// GitHub show files: a line break is a space, and reference links, underlined
// headings, indented code and some HTML work. It passes a `readme` object
// (lib/readme.js), which makes its links and images; without one the rules
// above hold.

import { escapeHtml, safeUrl } from "./html.js";
import { htmlAt, htmlBlock, startsHtmlBlock } from "./readme-html.js";

const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)[^`]*$/;
const HEADING = /^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$/;
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const QUOTE = /^ {0,3}> ?(.*)$/;
const LIST_ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*)|[ \t]*)$/;
const TABLE_DELIMITER = /^ {0,3}\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;
const BARE_URL = /^https?:\/\/[^\s<]+/;
const PUNCTUATION = /[!-/:-@[-`{-~]/;
const INDENTED_CODE = /^ {4}/;
const UNDERLINE = /^ {0,3}(=+|-+) *$/;
const ALERT = /^\[!(note|tip|important|warning|caution)\] *$/i;
// How far the end of a link's text or of emphasis is looked for, so a text
// full of brackets or asterisks doesn't take ages.
const MAX_SPAN = 2000;

/** Markdown text to HTML. Empty text gives "". */
export function renderMarkdown(text, readme = null) {
  if (!text) {
    return "";
  }
  let source = String(text).replace(/\r\n?/g, "\n").replace(/\t/g, "    ");
  if (!readme) {
    // A README has had its comments taken out already, except in code.
    source = source.replace(/<!--[\s\S]*?-->/g, "");
  }
  return blocks(source.split("\n"), false, readme);
}

function isBlank(line) {
  return line.trim() === "";
}

function indentOf(line) {
  return line.length - line.trimStart().length;
}

/** Does this line start a block of its own? */
function startsBlock(line, readme) {
  if (readme && startsHtmlBlock(line)) {
    return true;
  }
  return FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line) || LIST_ITEM.test(line);
}

/** Does this line end the paragraph before it? */
function endsParagraph(line, readme) {
  const item = readme && line.match(LIST_ITEM);
  if (item && /\d/.test(item[2]) && parseInt(item[2], 10) !== 1) {
    // "…in the year\n2024. It" is a sentence that goes on, not a list.
    return false;
  }
  return startsBlock(line, readme);
}

/**
 * Render a list of lines as blocks. In a tight list item, paragraphs are
 * not wrapped in <p>, so items keep the spacing of a list.
 */
function blocks(lines, tight, readme) {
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

    if (readme && INDENTED_CODE.test(line)) {
      const code = [];
      while (index < lines.length && (INDENTED_CODE.test(lines[index]) || isBlank(lines[index]))) {
        code.push(lines[index].slice(4));
        index += 1;
      }
      out.push(`<pre><code>${escapeHtml(code.join("\n").trimEnd())}</code></pre>`);
      continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      out.push(headingHtml(heading[1].length, heading[2] || "", readme));
      index += 1;
      continue;
    }

    if (readme && startsHtmlBlock(line)) {
      // To the next blank line, but a <pre> to its end.
      const isPre = /^ *<pre[\s>]/i.test(line);
      const html = [];
      while (index < lines.length && (isPre || !isBlank(lines[index]))) {
        html.push(lines[index]);
        index += 1;
        if (isPre && /<\/pre>/i.test(html[html.length - 1])) {
          break;
        }
      }
      out.push(htmlBlock(html.join("\n"), readme));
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
      const alert = readme && quoted[0].match(ALERT);
      if (alert) {
        // > [!NOTE]
        quoted[0] = `**${alert[1][0].toUpperCase()}${alert[1].slice(1).toLowerCase()}**`;
        quoted.splice(1, 0, "");
      }
      out.push(`<blockquote>${blocks(quoted, false, readme)}</blockquote>`);
      continue;
    }

    if (LIST_ITEM.test(line)) {
      index = list(lines, index, out, readme);
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && TABLE_DELIMITER.test(lines[index + 1])) {
      index = table(lines, index, out, readme);
      continue;
    }

    // A paragraph: up to a blank line or the start of another block.
    const paragraph = [line];
    index += 1;
    let underline = null;
    while (index < lines.length && !isBlank(lines[index])) {
      underline = readme && lines[index].match(UNDERLINE);
      if (underline || endsParagraph(lines[index], readme)) {
        break;
      }
      paragraph.push(lines[index]);
      index += 1;
    }
    const content = paragraphHtml(paragraph, readme);
    if (underline) {
      // A heading underlined with === or ---.
      out.push(headingHtml(underline[1][0] === "=" ? 1 : 2, paragraph.map((part) => part.trim()).join(" "), readme));
      index += 1;
      continue;
    }
    out.push(tight ? content : `<p>${content}</p>`);
  }
  return out.join("");
}

/** A heading. It sits under the panel's own headings: # is the panel's h4. */
function headingHtml(depth, text, readme) {
  const level = Math.min(depth + 3, 6);
  const content = inline(text, false, readme);
  const id = readme ? ` id="${escapeHtml(readme.headingId(content))}"` : "";
  return `<h${level}${id}>${content}</h${level}>`;
}

/** The lines of a paragraph. In a README only two spaces or a backslash at the end break a line. */
function paragraphHtml(lines, readme) {
  if (!readme) {
    return lines.map((line) => inline(line.trim().replace(/\\$/, ""))).join("<br>");
  }
  const text = lines.map((line, number) => {
    const isLast = number === lines.length - 1;
    return !isLast && /( {2}|\\)$/.test(line) ? `${line.replace(/\\$/, "").trim()}<br>` : line.trim();
  });
  // Read as one text: a tag or a link may run over several lines.
  return inline(text.join("\n"), false, readme);
}

/** A bullet or numbered list starting at lines[start]; returns the next index. */
function list(lines, start, out, readme) {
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
      } else if (!startsBlock(next, readme) && !body[body.length - 1].match(/^\s*$/)) {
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
    return `<li${task ? ' class="task"' : ""}>${checkbox}${blocks(body, !(loose || blankInside), readme)}</li>`;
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
function table(lines, start, out, readme) {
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
    return `<${tag}${align}>${inline(text || "", false, readme)}</${tag}>`;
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
  const end = Math.min(text.length, open + MAX_SPAN);
  for (let index = open; index < end; index += 1) {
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

/** The address after a README's reference link, "[name]" or nothing, or null when it has none. */
function referenceTarget(text, at, label, readme) {
  const explicit = text[at] === "[" ? text.slice(at, at + MAX_SPAN).match(/^\[([^\]]*)\]/) : null;
  const url = readme.reference((explicit && explicit[1]) || label);
  return url === undefined ? null : { url, length: explicit ? explicit[0].length : 0 };
}

/** A link or an image from its label (Markdown) and address. */
function linkOrImage(label, url, isImage, inLink, readme) {
  if (readme) {
    if (isImage) {
      return readme.image(url, label, {}, inLink);
    }
    const open = readme.openLink(url);
    return open ? `${open}${inline(label, true, readme)}</a>` : inline(label, false, readme);
  }
  // Release notes: an image is a link to it, never the image itself.
  const href = inLink ? "" : safeUrl(url);
  const content = isImage ? escapeHtml(label || "image") : inline(label, true);
  return href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${content}</a>` : content;
}

/** Text with emphasis, code and links, as HTML. Links inside links are not made. */
export function inline(text, insideLink = false, readme = null) {
  let out = "";
  let index = 0;
  while (index < text.length) {
    const character = text[index];
    const rest = text.slice(index);
    // Also inside an <a> of a README's own HTML.
    const inLink = insideLink || Boolean(readme && readme.anchorOpen);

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

    // [text](url) or ![alt](url); an image may be inside a link, a link may not.
    const image = character === "!" && text[index + 1] === "[";
    if (image || (character === "[" && !inLink)) {
      const open = image ? index + 1 : index;
      const close = closingBracket(text, open);
      const label = text.slice(open + 1, close);
      const target = close === -1
        ? null
        : linkTarget(text, close + 1) || (readme && referenceTarget(text, close + 1, label, readme));
      if (target) {
        out += linkOrImage(label, target.url, image, inLink, readme);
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

    if (readme && (character === "<" || character === "&")) {
      const found = htmlAt(rest, readme, inLink);
      if (found) {
        out += found.html;
        index += found.length;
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
        out += `<${emphasis.tag}>${inline(emphasis.inner, inLink, readme)}</${emphasis.tag}>`;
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
    if (end === -1 || end - innerStart > MAX_SPAN) {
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
