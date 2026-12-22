// A repository's README as HTML, for the details page.
//
// The text is Markdown, rendered by lib/markdown.js the way Gitea and GitHub
// show a file: it may hold some HTML (lib/readme-html.js), relative links and
// images, and links to its own headings. A Readme object goes along with the
// rendering and makes every link and image.
//
// Images are not loaded by the browser. Each one starts as a link with a
// data-image attribute; the panel asks Home Assistant for the image, which
// answers only for files of the repository itself, and puts it in place
// (components/readme.js). Any other image, such as a badge, stays a link.

import { escapeHtml, safeUrl } from "./html.js";
import { renderMarkdown } from "./markdown.js";

// A code block, which the replacements below leave alone.
const FENCED = "(?<fenced>^ *(?<fence>`{3,}(?!`)|~{3,}(?!~))[^\\n]*\\n(?:[\\s\\S]*?\\n)?? *\\k<fence>[`~]* *$)";
// Sections a README keeps out of the Home Assistant Marketplace, comments,
// and the scripts and styles that would otherwise show as text.
const LEFT_OUT = new RegExp(
  `${FENCED}|<!--\\s*ha-marketplace:exclude-start\\s*-->[\\s\\S]*?(?:<!--\\s*ha-marketplace:exclude-end\\s*-->|$(?![\\s\\S]))`
    + "|<!--[\\s\\S]*?-->|<(?<raw>script|style)\\b[^>]*>[\\s\\S]*?</\\k<raw>\\s*>",
  "gim",
);
// The address of a reference link, on a line of its own: [name]: https://…
const DEFINITION = new RegExp(`${FENCED}|^ {0,3}\\[(?<name>[^\\]\\n^][^\\]\\n]*)\\]:[ \\t]*<?(?<url>[^\\s>]+)>?[^\\n]*$`, "gm");

const ID_PREFIX = "readme-";

/** A link's name as references compare it: case and extra spaces don't count. */
function referenceKey(name) {
  return name.trim().replace(/\s+/g, " ").toLowerCase();
}

/** Makes the links, images and heading ids of one README. */
class Readme {
  /** path is where the README is in the repository, filesUrl the web address of the repository's files. */
  constructor(path, filesUrl) {
    this.filesUrl = safeUrl(filesUrl);
    this.folder = path.slice(0, path.lastIndexOf("/") + 1);
    this.references = new Map();
    this.slugs = new Map();
    // Inside an <a> of the README's own HTML (see readme-html.js).
    this.anchorOpen = false;
  }

  /** The text without what is not shown, with the reference links' addresses noted. */
  prepare(text) {
    return text
      .replace(/\r\n?/g, "\n")
      .replace(LEFT_OUT, (...found) => found.at(-1).fenced ?? "")
      .replace(DEFINITION, (...found) => {
        const { fenced, name, url } = found.at(-1);
        if (fenced !== undefined) {
          return fenced;
        }
        const key = referenceKey(name);
        if (!this.references.has(key)) {
          this.references.set(key, url);
        }
        return "";
      });
  }

  /** The address of a reference link, or undefined. */
  reference(name) {
    return this.references.get(referenceKey(name));
  }

  /** A full address: relative ones are completed as on the server's own page. "" when it is not usable. */
  resolve(address) {
    const absolute = safeUrl(address);
    if (absolute || !this.filesUrl) {
      return absolute;
    }
    try {
      // "/docs" is the repository's docs folder, not the server's.
      const relative = address.startsWith("/") && !address.startsWith("//") ? `.${address}` : address;
      const base = relative === address ? this.filesUrl + this.folder : this.filesUrl;
      return safeUrl(new URL(relative, base).href);
    } catch (error) {
      return "";
    }
  }

  /** The id of a heading or a named place, kept apart from the panel's own ids. */
  elementId(name) {
    return ID_PREFIX + name;
  }

  /** The id of a heading, from its text, as GitHub and Gitea make them. */
  headingId(html) {
    const slug = html
      .replace(/<[^>]*>|&[#\w]+;/g, "")
      .trim()
      .toLowerCase()
      .replace(/[^\p{L}\p{N}\p{M}\s_-]/gu, "")
      .replace(/\s/g, "-");
    const used = this.slugs.get(slug) || 0;
    this.slugs.set(slug, used + 1);
    return this.elementId(used ? `${slug}-${used}` : slug);
  }

  /** The opening tag of a link, or "" for an address that can't be one. */
  openLink(address, attributes = "") {
    if (address.startsWith("#")) {
      let name = address.slice(1);
      try {
        name = decodeURIComponent(name);
      } catch (error) {
        // Used as it is.
      }
      return name ? `<a href="#" data-action="readme-anchor" data-anchor="${escapeHtml(this.elementId(name))}">` : "";
    }
    const href = this.resolve(address);
    return href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer"${attributes}>` : "";
  }

  /**
   * What the panel asks Home Assistant for: the path from the repository's
   * root for a file at this version, else the full address.
   */
  imageSource(href) {
    if (!this.filesUrl || !href.startsWith(this.filesUrl)) {
      return href;
    }
    try {
      return `/${decodeURIComponent(new URL(href).pathname.slice(new URL(this.filesUrl).pathname.length))}`;
    } catch (error) {
      return href;
    }
  }

  /** An image: a link with its description until the panel has the image. Inside a link, only the description. */
  image(address, alt, { width, height } = {}, inLink = false) {
    const text = escapeHtml(alt || "image");
    const href = address ? this.resolve(address) : "";
    if (!href) {
      return escapeHtml(alt);
    }
    let attributes = ` data-image="${escapeHtml(this.imageSource(href))}"`;
    if (/^\d{1,4}(px|%)?$/.test(width || "")) {
      attributes += ` data-width="${width}"`;
    }
    if (/^\d{1,4}(px)?$/.test(height || "")) {
      attributes += ` data-height="${height}"`;
    }
    return inLink ? `<span${attributes}>${text}</span>` : `${this.openLink(href, attributes)}${text}</a>`;
  }
}

/** A README, as gitea_marketplace/readme answers it, as HTML. */
export function renderReadme({ text, path, files_url: filesUrl }) {
  const readme = new Readme(path, filesUrl);
  return renderMarkdown(readme.prepare(text), readme);
}
