// The README on a details page: folded away, and read from the repository
// only when it is unfolded.

import * as api from "../lib/api.js";
import { actionButton, escapeHtml, workingLabel } from "../lib/html.js";
import { renderReadme } from "../lib/readme.js";

// What Home Assistant sends for an image (readme.py); nothing else becomes an <img>.
const IMAGE_DATA_URL = /^data:image\/(png|jpeg|gif|webp|svg\+xml);base64,[A-Za-z0-9+/]+=*$/;

// How many images are asked for at the same time, and per README.
const IMAGE_REQUESTS = 4;
const MAX_IMAGES = 100;

/** True if value is an image's data: URL as the backend sends it. */
export function isImageUrl(value) {
  return typeof value === "string" && IMAGE_DATA_URL.test(value);
}

/** The folded section; the panel puts a ReadmeText in it when it is open. */
export function readmeCard(details, open = false) {
  return `
    <details class="card readme" data-readme="${escapeHtml(details.id)}" data-version="${escapeHtml(details.available_version)}"${open ? " open" : ""}>
      <summary>README</summary>
      <div class="readme-body"></div>
    </details>`;
}

/** The answer of gitea_marketplace/readme as HTML. */
export function readmeHtml(readme) {
  if (!readme || !readme.text.trim()) {
    return '<p class="notes empty">This repository has no README.</p>';
  }
  try {
    return `<div class="notes markdown">${renderReadme(readme)}</div>`;
  } catch (error) {
    // Too deeply nested to render: its plain text.
    return `<div class="notes markdown"><pre><code>${escapeHtml(readme.text)}</code></pre></div>`;
  }
}

/**
 * The text of one README, in an element of its own. The panel moves that
 * element along when it redraws, so images neither load again nor jump.
 */
export class ReadmeText {
  constructor(getHass, id, version) {
    this._getHass = getHass;
    this._id = id;
    this._version = version;
    this.element = document.createElement("div");
  }

  /** Whether this is the README of an item at a version. */
  isOf(id, version) {
    return this._id === id && this._version === version;
  }

  async load() {
    this.element.innerHTML = workingLabel("Loading…");
    try {
      const { readme } = await api.getReadme(this._getHass(), this._id);
      this.element.innerHTML = readmeHtml(readme);
    } catch (error) {
      const reason = (error && error.message) || String(error);
      this.element.innerHTML = `
        <p class="notes empty">The README could not be read: ${escapeHtml(reason)}</p>
        <div class="readme-retry">${actionButton("reload-readme", "Try again")}</div>`;
      return;
    }
    await this._loadImages();
  }

  async _loadImages() {
    const places = new Map();
    for (const place of this.element.querySelectorAll("[data-image]")) {
      const source = place.dataset.image;
      places.set(source, [...(places.get(source) || []), place]);
    }
    const queue = [...places].slice(0, MAX_IMAGES);
    const worker = async () => {
      // Not on the page any more (another README was opened): stop asking.
      while (queue.length > 0 && this.element.isConnected) {
        const [source, elements] = queue.shift();
        try {
          const { image } = await api.getReadmeImage(this._getHass(), this._id, source);
          if (isImageUrl(image)) {
            elements.forEach((element) => showImage(element, image));
          }
        } catch (error) {
          // It stays a link.
        }
      }
    };
    await Promise.all(Array.from({ length: IMAGE_REQUESTS }, worker));
  }
}

/** Put an image in the place of its description. */
function showImage(place, url) {
  const image = document.createElement("img");
  image.src = url;
  image.alt = place.textContent;
  const { width, height } = place.dataset;
  if (width) {
    image.style.width = /%$/.test(width) ? width : `${parseInt(width, 10)}px`;
  } else if (height) {
    image.style.height = `${parseInt(height, 10)}px`;
  }
  place.replaceChildren(image);
}
