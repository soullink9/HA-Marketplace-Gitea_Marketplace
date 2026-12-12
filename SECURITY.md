# Security

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub: open the
[Security tab](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/security) and choose
**Report a vulnerability**. Never put a vulnerability in a public issue.

Say what you found, how to reproduce it, and which version of Gitea Marketplace and Home Assistant you used.

## Supported versions

Only the latest release gets fixes; Gitea Marketplace supports only the latest Home Assistant release.

## Dependencies

Gitea Marketplace installs no Python packages of its own (`requirements` in `manifest.json` is empty): at run time it
uses only the libraries that come with Home Assistant, such as aiohttp, so keeping Home Assistant up to date keeps those
patched. The panel loads no npm packages. The tools for the checks are pinned (see
[CONTRIBUTING.md](CONTRIBUTING.md#releasing)) and moved forward in a release when a new version is out.

## Fixes

A fix ships as a normal release. Its changelog credits the reporter, if they wish.

How Gitea Marketplace handles your access token, what it downloads and what it never does is in
[Privacy](docs/Privacy.md).
