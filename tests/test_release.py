"""The release scripts, version agreement, the workflows' rules and the no-telemetry check."""

from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import threading
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_package  # noqa: E402  (scripts/ is not a package)
import check_package  # noqa: E402
import plan_github_releases  # noqa: E402
import project  # noqa: E402
import publish_gitea_release  # noqa: E402
import release_notes  # noqa: E402

GITEA_WORKFLOWS = sorted((ROOT / ".gitea" / "workflows").glob("*.yml"))
GITHUB_WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
WORKFLOWS = GITEA_WORKFLOWS + GITHUB_WORKFLOWS
PUBLIC_REPOSITORY = "soullink9/HA-Marketplace-Gitea_Marketplace"


def load_workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def steps(workflow: dict) -> Iterator[dict]:
    for job in workflow["jobs"].values():
        yield from job.get("steps", [])


# ---------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tag", "valid"),
    [
        ("v2026.11.29", True),
        ("V2026.11.29", True),
        ("v2026.1.5", True),
        ("v2026.11.29.2", True),
        ("v2026.11.29.10", True),
        ("v2026.01.05", False),
        ("v2026.11.29.1", False),
        ("v2026.11.29.0", False),
        ("v2026.13.1", False),
        ("v2026.11.32", False),
        ("v2026.11.29-R2", False),
        ("2026.11.29", False),
        ("v0.5.1", False),
        ("v2026.11.29\nx", False),
        ("v2026.11.29 ; rm", False),
    ],
)
def test_tag_pattern(tag: str, valid: bool) -> None:
    assert project.is_release_tag(tag) is valid


def test_versions_sort_numerically() -> None:
    versions = ["2026.11.30", "2026.11.29.10", "2026.11.29", "2026.11.29.2", "2026.2.1"]
    assert sorted(versions, key=project.version_key) == [
        "2026.2.1",
        "2026.11.29",
        "2026.11.29.2",
        "2026.11.29.10",
        "2026.11.30",
    ]


def test_manifest_version_is_a_date_with_a_changelog_section() -> None:
    version = project.manifest_version()
    assert project.is_release_tag(f"v{version}"), version
    assert project.changelog_section(version), f"CHANGELOG.md has no '## {version}' section"


def test_minimum_home_assistant_agrees_everywhere() -> None:
    """hacs.json, the README and Installation "Needs" lines and CONTRIBUTING.md name the same release."""
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    assert re.fullmatch(r"\d{4}\.\d{1,2}\.0", minimum)
    short = minimum.removesuffix(".0")
    needs = f"**Needs:** Home Assistant {short} or newer"
    assert needs in (ROOT / "README.md").read_text(encoding="utf-8")
    assert needs in (ROOT / "docs" / "Installation.md").read_text(encoding="utf-8")
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    marketplace = contributing.split("### The Marketplace", 1)[1].split("\n### ", 1)[0]
    assert f"`{minimum}`" in marketplace
    assert "zip_release" not in json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))


def test_every_docs_page_is_linked_from_the_readme() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for page in (ROOT / "docs").glob("*.md"):
        assert f"(docs/{page.name})" in readme, page.name


# ---------------------------------------------------------------------
# Release notes
# ---------------------------------------------------------------------


def test_release_notes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    version = project.manifest_version()
    tag = f"v{version}"
    out = tmp_path / "notes.md"
    assert release_notes.main([tag, PUBLIC_REPOSITORY, str(out)]) == 0
    assert capsys.readouterr().out.strip() == f"title=V{version}"

    notes = out.read_text(encoding="utf-8")
    public = f"https://github.com/{PUBLIC_REPOSITORY}"
    assert notes.startswith("## Install\n")
    assert f"{public}/releases/download/{tag}/gitea_marketplace.zip" in notes
    assert f"{public}/blob/{tag}/docs/Installation.md" in notes
    assert "\n## What's changed\n" in notes
    # Every link is absolute.
    assert not re.search(r"\]\((?!https?://)", notes)


def test_release_notes_make_relative_links_absolute(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_notes, "manifest_version", lambda: "2026.11.29")
    monkeypatch.setattr(
        release_notes,
        "changelog_section",
        lambda version: "- See [Settings](docs/Settings.md), [the site](https://example.com) and [below](#x).",
    )
    _, notes = release_notes.build_notes("v2026.11.29", PUBLIC_REPOSITORY)
    assert f"(https://github.com/{PUBLIC_REPOSITORY}/blob/v2026.11.29/docs/Settings.md)" in notes
    assert "(https://example.com)" in notes
    assert "(#x)" in notes


@pytest.mark.parametrize(
    ("tag", "repository", "manifest", "changelog", "message"),
    [
        ("v2026.01.05", PUBLIC_REPOSITORY, "2026.1.5", "x", "not a release tag"),
        ("v2026.11.29", PUBLIC_REPOSITORY, "2026.11.28", "x", "doesn't match"),
        ("v2026.11.29", PUBLIC_REPOSITORY, "2026.11.29", None, "no '## 2026.11.29'"),
        ("v2026.11.29", "not a repository", "2026.11.29", "x", "owner/repository"),
    ],
)
def test_release_notes_refuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tag, repository, manifest, changelog, message, capsys
) -> None:
    monkeypatch.setattr(release_notes, "manifest_version", lambda: manifest)
    monkeypatch.setattr(release_notes, "changelog_section", lambda version: changelog)
    assert release_notes.main([tag, repository, str(tmp_path / "notes.md")]) == 1
    assert message in capsys.readouterr().err
    assert not (tmp_path / "notes.md").exists()


# ---------------------------------------------------------------------
# The zip
# ---------------------------------------------------------------------


def test_package_is_repeatable_and_complete() -> None:
    assert build_package.main() == 0
    first = project.PACKAGE.read_bytes()
    assert build_package.main() == 0
    assert project.PACKAGE.read_bytes() == first

    with zipfile.ZipFile(project.PACKAGE) as archive:
        names = archive.namelist()
    assert names == sorted(names)
    assert all(name.startswith("gitea_marketplace/") for name in names)
    assert "gitea_marketplace/manifest.json" in names
    assert "gitea_marketplace/LICENSE" in names
    assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)


def test_package_check_finds_problems(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bad = tmp_path / "gitea_marketplace.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"domain": "other", "version": "1.0.0"}))
        archive.writestr("gitea_marketplace/manifest.json", json.dumps({"domain": "other", "version": "1.0.0"}))
        archive.writestr("gitea_marketplace/brand/icon.png", b"not a png")
    monkeypatch.setattr(check_package, "PACKAGE", bad)
    problems = "\n".join(check_package.problems())
    assert "Outside the gitea_marketplace/ folder" in problems
    assert "Missing:" in problems
    assert "LICENSE" in problems
    assert "is for 'other'" in problems
    assert "has version '1.0.0'" in problems
    assert "icon.png must be a 256x256 PNG" in problems
    assert "icon@2x.png is missing" in problems
    assert check_package.main() == 1


# ---------------------------------------------------------------------
# Planning the GitHub releases
# ---------------------------------------------------------------------


def test_plan_lists_missing_releases_oldest_first() -> None:
    tags = ["v0.5.1", "v2026.11.29.10", "v2026.11.29", "v2026.11.29.2", "v2026.11.30", "v2026.12.1"]
    releases = [
        {"tagName": "v2026.11.29", "isDraft": False},
        {"tagName": "v2026.11.30", "isDraft": True},
        {"tagName": "v0.5.1", "isDraft": False},
    ]
    missing, latest, skipped = plan_github_releases.plan(tags, releases)
    assert missing == ["v2026.11.29.2", "v2026.11.29.10", "v2026.11.30", "v2026.12.1"]
    assert latest == "v2026.12.1"
    assert skipped == ["v0.5.1"]


def test_plan_writes_github_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(plan_github_releases, "git_tags", lambda: ["v2026.11.29", "v0.1.0"])
    releases = tmp_path / "releases.json"
    releases.write_text("[]", encoding="utf-8")
    output = tmp_path / "output"
    assert plan_github_releases.main([str(releases), str(output)]) == 0
    assert output.read_text(encoding="utf-8") == 'tags=["v2026.11.29"]\nlatest=v2026.11.29\ncount=1\n'


def test_plan_with_nothing_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(plan_github_releases, "git_tags", lambda: ["v2026.11.29"])
    releases = tmp_path / "releases.json"
    releases.write_text(json.dumps([{"tagName": "v2026.11.29", "isDraft": False}]), encoding="utf-8")
    output = tmp_path / "output"
    assert plan_github_releases.main([str(releases), str(output)]) == 0
    assert "tags=[]\n" in output.read_text(encoding="utf-8")
    assert "count=0\n" in output.read_text(encoding="utf-8")


# ---------------------------------------------------------------------
# Publishing on Gitea, against a fake Gitea server
# ---------------------------------------------------------------------


class FakeGiteaReleases:
    """The release API of one repository, in memory."""

    def __init__(self) -> None:
        self.releases: dict[int, dict] = {}
        self.requests: list[tuple[str, str, str | None]] = []
        self.next_id = 1

    def handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def _answer(self, status: int, body: dict | None = None) -> None:
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                fake.requests.append((self.command, self.path, self.headers.get("Authorization")))
                if self.headers.get("Authorization") != "token secret":
                    self._answer(401)
                    return
                prefix = "/api/v1/repos/owner/repo/releases"
                path = self.path.split("?", 1)[0]
                if self.command == "GET" and path.startswith(f"{prefix}/tags/"):
                    tag = path.rsplit("/", 1)[1]
                    found = [r for r in fake.releases.values() if r["tag_name"] == tag]
                    self._answer(200, found[0]) if found else self._answer(404)
                elif self.command == "POST" and path == prefix:
                    release = {**json.loads(body), "id": fake.next_id, "assets": []}
                    fake.releases[fake.next_id] = release
                    fake.next_id += 1
                    self._answer(201, release)
                elif self.command == "PATCH" and re.fullmatch(rf"{prefix}/\d+", path):
                    release = fake.releases[int(path.rsplit("/", 1)[1])]
                    release.update(json.loads(body))
                    self._answer(200, release)
                elif self.command == "DELETE" and "/assets/" in path:
                    release_id, asset_id = int(path.split("/")[-3]), int(path.split("/")[-1])
                    release = fake.releases[release_id]
                    release["assets"] = [a for a in release["assets"] if a["id"] != asset_id]
                    self._answer(204)
                elif self.command == "POST" and path.endswith("/assets"):
                    release = fake.releases[int(path.split("/")[-2])]
                    name = self.path.split("name=", 1)[1]
                    asset = {"id": fake.next_id, "name": name, "size": len(body)}
                    fake.next_id += 1
                    release["assets"].append(asset)
                    self._answer(201, asset)
                else:
                    self._answer(400)

            do_GET = do_POST = do_PATCH = do_DELETE = _handle

        return Handler


@pytest.fixture
def fake_gitea(socket_enabled) -> Iterator[tuple[FakeGiteaReleases, str]]:
    """A release API on localhost; Home Assistant's test plugin blocks sockets unless asked."""
    fake = FakeGiteaReleases()
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake.handler())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake, f"http://127.0.0.1:{server.server_address[1]}/api/v1"
    finally:
        server.shutdown()
        server.server_close()


def test_publish_creates_then_updates_the_release(
    fake_gitea, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    fake, api_url = fake_gitea
    monkeypatch.setenv("GITEA_API_URL", api_url)
    monkeypatch.setenv("GITEA_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITEA_TOKEN", "secret")
    notes = tmp_path / "notes.md"
    notes.write_text("## Install\n", encoding="utf-8")
    package = tmp_path / "gitea_marketplace.zip"
    package.write_bytes(b"zip")

    args = ["v2026.11.29", "abc123", "V2026.11.29", str(notes), str(package)]
    assert publish_gitea_release.main(args) == 0
    (release,) = fake.releases.values()
    assert release["tag_name"] == "v2026.11.29"
    assert release["target_commitish"] == "abc123"
    assert release["name"] == "V2026.11.29"
    assert release["body"] == "## Install\n"
    assert [asset["name"] for asset in release["assets"]] == ["gitea_marketplace.zip"]

    # Running again updates the notes and replaces the file instead of adding a second one.
    notes.write_text("## Install\n\nFixed notes\n", encoding="utf-8")
    assert publish_gitea_release.main(args) == 0
    assert len(fake.releases) == 1
    assert release["body"].endswith("Fixed notes\n")
    assert [asset["name"] for asset in release["assets"]] == ["gitea_marketplace.zip"]
    assert any(method == "DELETE" for method, _, _ in fake.requests)
    assert "secret" not in capsys.readouterr().out


def test_publish_refuses_a_bad_tag_before_any_request(fake_gitea, tmp_path: Path, monkeypatch) -> None:
    fake, api_url = fake_gitea
    monkeypatch.setenv("GITEA_API_URL", api_url)
    monkeypatch.setenv("GITEA_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITEA_TOKEN", "secret")
    notes = tmp_path / "notes.md"
    notes.write_text("x", encoding="utf-8")
    assert publish_gitea_release.main(["v1.0.0", "abc", "V1.0.0", str(notes), str(notes)]) == 1
    assert fake.requests == []


def test_publish_reports_a_rejected_token(fake_gitea, tmp_path: Path, monkeypatch, capsys) -> None:
    _, api_url = fake_gitea
    monkeypatch.setenv("GITEA_API_URL", api_url)
    monkeypatch.setenv("GITEA_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITEA_TOKEN", "wrong")
    notes = tmp_path / "notes.md"
    notes.write_text("x", encoding="utf-8")
    assert publish_gitea_release.main(["v2026.11.29", "abc", "V2026.11.29", str(notes), str(notes)]) == 1
    error = capsys.readouterr().err
    assert "HTTP 401" in error
    assert "wrong" not in error


# ---------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------


def test_no_telemetry() -> None:
    """Every workflow turns off the telemetry of the tools it runs, at the top level."""
    assert len(GITEA_WORKFLOWS) == 2
    assert len(GITHUB_WORKFLOWS) == 3
    for path in WORKFLOWS:
        env = load_workflow(path).get("env") or {}
        assert env.get("GH_TELEMETRY") == "false", path.name
        assert env.get("DO_NOT_TRACK") == "1", path.name


def test_workflows_use_bash() -> None:
    for path in WORKFLOWS:
        assert load_workflow(path)["defaults"]["run"]["shell"] == "bash", path.name
    for script in (ROOT / "scripts").glob("*.sh"):
        lines = script.read_text(encoding="utf-8").splitlines()
        assert lines[0] == "#!/usr/bin/env bash", script.name
        assert "set -euo pipefail" in lines, script.name


def test_gitea_workflows_use_no_actions() -> None:
    for path in GITEA_WORKFLOWS:
        assert not any("uses" in step for step in steps(load_workflow(path))), path.name
        image = next(iter(load_workflow(path)["jobs"].values()))["container"]["image"]
        assert re.fullmatch(r"python:3\.14-[a-z]+@sha256:[0-9a-f]{64}", image), path.name


def test_github_actions_are_pinned_by_commit() -> None:
    for path in GITHUB_WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        for line in re.findall(r"uses: (\S+)", text):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", line), f"{path.name}: {line}"


def test_checkout_only_where_pull_requests_never_run() -> None:
    """actions/checkout reports to GitHub on pull requests; those workflows fetch with plain git."""
    for path in GITHUB_WORKFLOWS:
        workflow = load_workflow(path)
        triggers = workflow.get("on", workflow.get(True))
        uses = [step.get("uses", "") for step in steps(workflow)]
        if "pull_request" in triggers:
            assert not any(use.startswith("actions/checkout@") for use in uses), path.name
        for step in steps(workflow):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False, path.name


def test_ruff_is_pinned_by_hash() -> None:
    text = (ROOT / "requirements-ci.txt").read_text(encoding="utf-8")
    assert re.search(r"^ruff==\d+\.\d+\.\d+ \\$", text, re.MULTILINE)
    assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", text)) >= 10
