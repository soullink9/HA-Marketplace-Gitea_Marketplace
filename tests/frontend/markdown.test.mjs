// Frontend tests: Markdown in release notes and blueprint descriptions.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { renderMarkdown } from "../../custom_components/gitea_marketplace/frontend/lib/markdown.js";

test("headings, paragraphs and GitHub-style line breaks", () => {
  assert.equal(renderMarkdown(""), "");
  assert.equal(renderMarkdown("# Title"), "<h4>Title</h4>");
  assert.equal(renderMarkdown("### Fixes ###"), "<h6>Fixes</h6>");
  assert.equal(renderMarkdown("one\ntwo\r\n\r\nthree"), "<p>one<br>two</p><p>three</p>");
  assert.equal(renderMarkdown("---"), "<hr>");
});

test("emphasis, code, strikethrough, and snake_case left alone", () => {
  assert.equal(
    renderMarkdown("**bold** __bold__ *em* _em_ ~~old~~ `a <b>` snake_case_name"),
    "<p><strong>bold</strong> <strong>bold</strong> <em>em</em> <em>em</em> <del>old</del> <code>a &lt;b&gt;</code> snake_case_name</p>",
  );
  assert.equal(renderMarkdown("2 * 3 * 4 and \\*not\\*"), "<p>2 * 3 * 4 and *not*</p>");
});

test("lists: bullets, numbers, nesting, tasks, loose", () => {
  assert.equal(
    renderMarkdown("* one\n* two\n  - inner\n3. x"),
    "<ul><li>one</li><li>two<ul><li>inner</li></ul></li></ul><ol start=\"3\"><li>x</li></ol>",
  );
  assert.equal(
    renderMarkdown("- [x] done\n- [ ] todo"),
    '<ul><li class="task"><input type="checkbox" disabled checked> done</li><li class="task"><input type="checkbox" disabled> todo</li></ul>',
  );
  assert.equal(renderMarkdown("1. a\n\n2. b"), "<ol><li><p>a</p></li><li><p>b</p></li></ol>");
});

test("links: markdown, bare and autolinks; only http and https", () => {
  const link = (url, text = url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  assert.equal(renderMarkdown("[docs](https://x.org/a_b)"), `<p>${link("https://x.org/a_b", "docs")}</p>`);
  assert.equal(
    renderMarkdown("**Full Changelog**: https://github.com/o/r/compare/v1...v2."),
    `<p><strong>Full Changelog</strong>: ${link("https://github.com/o/r/compare/v1...v2")}.</p>`,
  );
  assert.equal(renderMarkdown("(see https://x.org/a)"), `<p>(see ${link("https://x.org/a")})</p>`);
  assert.equal(renderMarkdown("<https://x.org>"), `<p>${link("https://x.org/", "https://x.org")}</p>`);
  assert.equal(renderMarkdown("[bad](javascript:alert(1))"), "<p>bad</p>");
  // Images are links, never loaded.
  assert.equal(renderMarkdown("![shot](https://x.org/a.png)"), `<p>${link("https://x.org/a.png", "shot")}</p>`);
});

test("quotes, code blocks and tables", () => {
  assert.equal(renderMarkdown("> **Note**\n> careful"), "<blockquote><p><strong>Note</strong><br>careful</p></blockquote>");
  assert.equal(renderMarkdown("```yaml\na: <b>\n```"), "<pre><code>a: &lt;b&gt;</code></pre>");
  assert.equal(
    renderMarkdown("| A | B |\n|---|--:|\n| 1 | 2 |"),
    '<div class="table"><table><thead><tr><th>A</th><th style="text-align: right">B</th></tr></thead>'
      + '<tbody><tr><td>1</td><td style="text-align: right">2</td></tr></tbody></table></div>',
  );
});

test("raw HTML is shown as text, comments dropped", () => {
  const html = renderMarkdown('<script>alert(1)</script><!-- hidden -->\n<img src=x onerror="alert(1)">');
  assert.ok(!html.includes("<script"));
  assert.ok(!html.includes("<img"));
  assert.ok(!html.includes("hidden"));
  assert.ok(html.includes("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"));
});

test("an image inside a link shows its description", () => {
  assert.equal(
    renderMarkdown("[![build](https://x.org/b.svg)](https://x.org/ci)"),
    '<p><a href="https://x.org/ci" target="_blank" rel="noopener noreferrer">build</a></p>',
  );
});
