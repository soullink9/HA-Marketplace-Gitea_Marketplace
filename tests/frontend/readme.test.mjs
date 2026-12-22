// Frontend tests: the README on the details page.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { isImageUrl, readmeHtml } from "../../custom_components/gitea_marketplace/frontend/components/readme.js";
import { renderReadme } from "../../custom_components/gitea_marketplace/frontend/lib/readme.js";

import { count, details, textOf } from "./fixtures.mjs";

const REPOSITORY = "https://git.example.com/o/r";
const FILES = `${REPOSITORY}/src/tag/v1/`;
const TARGET = 'target="_blank" rel="noopener noreferrer"';

function render(text, path = "README.md") {
  return renderReadme({ text, path, files_url: FILES });
}

test("the details have a folded README, unfolded only when asked", () => {
  const html = integrationDetails(details());
  assert.ok(html.includes('data-readme="gitea.example.com/owner/example#example" data-version="1.3.0">'));
  assert.ok(html.indexOf("data-readme") > html.indexOf("Fixed sensor availability"));
  assert.ok(html.indexOf("data-readme") < html.indexOf("data-facts"));
  assert.ok(integrationDetails(details(), null, null, { readmeOpen: true }).includes('data-version="1.3.0" open>'));
});

test("no README, an empty one, and one that can't be rendered", () => {
  assert.ok(readmeHtml(null).includes("no README"));
  assert.ok(readmeHtml({ text: " \n", path: "README.md", files_url: FILES }).includes("no README"));
  const nested = readmeHtml({ text: ">".repeat(200000), path: "README.md", files_url: FILES });
  assert.ok(nested.includes("<pre><code>&gt;"));
});

test("a line break is a space, as in a file; two spaces, a backslash or <br> break the line", () => {
  assert.equal(render("one\ntwo"), "<p>one\ntwo</p>");
  assert.equal(render("one  \ntwo\\\nthree<br/>four"), "<p>one<br>\ntwo<br>\nthree<br>four</p>");
  assert.equal(render("in the year\n2024. It"), "<p>in the year\n2024. It</p>");
});

test("numbered lists with nested lists and code", () => {
  assert.equal(
    render("1. one\n   more\n2. two\n   - a\n\n     ```\n     x\n     ```\n3. three"),
    "<ol><li>one\nmore</li><li><p>two</p><ul><li><p>a</p><pre><code>x</code></pre></li></ul></li><li>three</li></ol>",
  );
});

test("headings get ids that links to them find, underlined ones too", () => {
  assert.equal(render("## 🚀 Set-up & *use*"), '<h5 id="readme--set-up--use">🚀 Set-up &amp; <em>use</em></h5>');
  assert.equal(render("Title\n==="), '<h4 id="readme-title">Title</h4>');
  assert.equal(render("Part\n---\n\n# Part"), '<h5 id="readme-part">Part</h5><h4 id="readme-part-1">Part</h4>');
  assert.equal(render("[go](#set-up)"), '<p><a href="#" data-action="readme-anchor" data-anchor="readme-set-up">go</a></p>');
  assert.equal(render('<a name="here"></a>'), '<p><span id="readme-here"></span></p>');
});

test("relative links lead to the repository on its server", () => {
  const href = (address, path) => render(`[x](${address})`, path).match(/href="([^"]*)"/)?.[1];
  assert.equal(href("docs/Usage.md#icons"), `${FILES}docs/Usage.md#icons`);
  assert.equal(href("/LICENSE", "docs/README.md"), `${FILES}LICENSE`);
  assert.equal(href("../LICENSE", "docs/README.md"), `${FILES}LICENSE`);
  assert.equal(href("//example.org/a"), "https://example.org/a");
  assert.equal(href("https://example.org/a"), "https://example.org/a");
  assert.equal(href("javascript:alert(1)"), undefined);
  assert.equal(href("mailto:a@b.c"), undefined);
});

test("reference links and images", () => {
  const link = `<a href="https://x.org/" ${TARGET}>`;
  assert.equal(render("[Site][s], [S][], [s]\n\n[S]: https://x.org 'Title'"), `<p>${link}Site</a>, ${link}S</a>, ${link}s</a></p>`);
  assert.equal(
    render("[![CI][badge]][s]\n\n[badge]: https://x.org/b.svg\n[s]: <https://x.org>"),
    `<p>${link}<span data-image="https://x.org/b.svg">CI</span></a></p>`,
  );
  assert.equal(render("[not a link] [x][y]"), "<p>[not a link] [x][y]</p>");
});

test("images wait as links and name what to ask Home Assistant for", () => {
  assert.equal(
    render("![Panel](docs/my%20panel.png?raw=true)"),
    `<p><a href="${FILES}docs/my%20panel.png?raw=true" ${TARGET} data-image="/docs/my panel.png">Panel</a></p>`,
  );
  assert.ok(render("![x](../a.png)", "docs/README.md").includes('data-image="/a.png"'));
  assert.ok(render("![x](https://img.shields.io/b.svg)").includes('data-image="https://img.shields.io/b.svg"'));
  assert.ok(render('<img src="logo.png"\n  width="50%" alt="Logo">').includes('data-image="/logo.png" data-width="50%">Logo</a>'));
  assert.equal(render("![x](data:text/html,hi)"), "<p>x</p>");
  // The browser itself never gets an address to load.
  assert.ok(!render("![x](a.png) <img src=b.png> ![y](https://x.org/c.png)").includes("<img"));
});

test("HTML blocks: centred logo, details with Markdown inside, tables", () => {
  assert.equal(
    render('<p align="center">\n  <a href="https://x.org"><img src="logo.png"></a>\n</p>\n\ntext'),
    `<p style="text-align: center">\n  <a href="https://x.org/" ${TARGET}><span data-image="/logo.png">image</span></a>\n</p><p>text</p>`,
  );
  assert.equal(
    render("<details>\n<summary>More &amp; <b>more</b></summary>\n\n- **one**\n\n</details>"),
    "<details>\n<summary>More &amp; <b>more</b></summary><ul><li><strong>one</strong></li></ul></details>",
  );
  assert.equal(render('<table><tr><td colspan="2">**x**</td></tr></table>'), '<table><tr><td colspan="2">**x**</td></tr></table>');
  assert.equal(render("<pre>\na\n\n  b\n</pre>"), "<pre>\na\n\n  b\n</pre>");
  assert.equal(render("<center>x</center>"), '<div style="text-align: center">x</div>');
});

test("HTML is made safe: no scripts, handlers, styles, frames or panel actions", () => {
  const html = render(
    [
      '<img src=x onerror="alert(1)">',
      "<script>alert(1)</script>",
      '<p onclick="alert(1)" style="position:fixed" class="dialog" data-action="uninstall">p</p>',
      '<a href="javascript:alert(1)" onmouseover=alert(1)>bad</a>',
      '<a href="&quot; onclick=&quot;alert(1)">quoted</a>',
      '<iframe src="https://x.org"></iframe><svg onload=alert(1)><style>*{}</style>',
      '![a" onerror="alert(1)](x.png)',
      '<b id=\'x" onclick="alert(1)\'>b</b>',
      "<button data-action=uninstall>Go</button>",
    ].join("\n\n"),
  );
  const tags = html.match(/<[^>]*>/g).join("\n").replace(/"[^"]*"/g, '""');
  assert.ok(!/<(img|script|iframe|svg|style|button)|\son\w+=|class=|data-action/i.test(tags), tags);
  assert.ok(!/javascript:/i.test(html));
  assert.ok(!html.includes("position"));
});

test("unknown tags and stray characters are text", () => {
  assert.equal(textOf(render("a < b, <your-token>, AT&T &copy;")), "a &lt; b, &lt;your-token&gt;, AT&amp;T &copy;");
  assert.equal(render("`<b>&amp;`"), "<p><code>&lt;b&gt;&amp;amp;</code></p>");
});

test("comments and sections left out of the Marketplace, but not from code", () => {
  const start = "<!-- ha-marketplace:exclude-start -->";
  const end = "<!-- ha-marketplace:exclude-end -->";
  assert.equal(render(`a\n\n${start}\nhidden\n${end}\n\nb<!-- c -->`), "<p>a</p><p>b</p>");
  assert.equal(render(`a\n\n${start}\nhidden`), "<p>a</p>");
  assert.equal(
    render("```html\n<!-- kept -->\n[a]: https://x.org\n```"),
    "<pre><code>&lt;!-- kept --&gt;\n[a]: https://x.org</code></pre>",
  );
});

test("indented code and alerts", () => {
  assert.equal(render("Run:\n\n    a\n\n      b\n\nthen"), "<p>Run:</p><pre><code>a\n\n  b</code></pre><p>then</p>");
  assert.equal(render("> [!WARNING]\n> Careful"), "<blockquote><p><strong>Warning</strong></p><p>Careful</p></blockquote>");
});

test("a README full of brackets, stars and tags takes no ages", () => {
  const start = Date.now();
  for (const text of ["[", "*a ", "<a ", "![", "&", "`", "<!-- "]) {
    render(text.repeat(Math.floor(50000 / text.length)));
  }
  assert.ok(Date.now() - start < 10000, `${Date.now() - start} ms`);
});

test("only image data from Home Assistant becomes an image", () => {
  assert.ok(isImageUrl("data:image/svg+xml;base64,AAAA"));
  assert.ok(isImageUrl("data:image/jpeg;base64,AAA="));
  assert.ok(!isImageUrl("data:text/html;base64,AAAA"));
  assert.ok(!isImageUrl("https://x.org/a.png"));
  assert.ok(!isImageUrl(null));
  assert.equal(count(render("![a](a.png)"), "data-image"), 1);
});
