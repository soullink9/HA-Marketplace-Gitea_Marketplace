"""The README on the details page: finding it, its images, and what is never fetched."""

import base64

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

from custom_components.gitea_marketplace.api import GiteaClient, GiteaConnectionError
from custom_components.gitea_marketplace.const import DOMAIN, MAX_README_BYTES, MAX_README_IMAGE_BYTES
from custom_components.gitea_marketplace.github import GitHubClient
from custom_components.gitea_marketplace.models import integration_id
from custom_components.gitea_marketplace.readme import image_type

from .conftest import setup_entry
from .fake_gitea import BASE_URL, INSTANCE, FakeGitea, FakeRepo, integration_files

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")
PNG = b"\x89PNG\r\n\x1a\n" + b"image"
SVG = b'\xef\xbb\xbf<?xml version="1.0"?>\n<!-- logo -->\n<svg xmlns="http://www.w3.org/2000/svg"/>'


@pytest.fixture
def repo(gitea: FakeGitea) -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", {**integration_files("example"), "README.md": b"# Next"}, "a" * 40)
    repo.add_release("v1.2.0", {**integration_files("example", "1.2.0"), "README.md": b"\xef\xbb\xbf# Example\n"})
    return repo


@pytest.fixture
async def ws(hass: HomeAssistant, hass_ws_client, repo: FakeRepo, config_dir: str):
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def call(message_type: str, **data):
        data = {"integration_id": EXAMPLE_ID, **data}
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/{message_type}", **data})
        return await client.receive_json()

    return call


async def readme(ws) -> dict | None:
    response = await ws("readme")
    assert response["success"], response
    return response["result"]["readme"]


async def image(ws, source: str) -> str | None:
    response = await ws("readme/image", source=source)
    assert response["success"], response
    return response["result"]["image"]


def file_reads(gitea: FakeGitea) -> list[tuple]:
    return [args for name, args in gitea.calls if name == "get_file"]


async def test_readme_of_the_version_on_offer(ws) -> None:
    assert await readme(ws) == {
        "text": "# Example\n",
        "path": "README.md",
        "files_url": f"{BASE_URL}/owner/example/src/tag/v1.2.0/",
    }


async def test_details_do_not_read_it(ws, gitea: FakeGitea) -> None:
    gitea.calls.clear()
    assert (await ws("integration"))["success"]
    assert file_reads(gitea) == []


@pytest.mark.parametrize(
    ("files", "path"),
    [
        (["readme.MD", "README"], "readme.MD"),
        (["README.txt"], "README.txt"),
        ([".github/README.md", "docs/README.md"], ".github/README.md"),
        (["docs/readme.md"], "docs/readme.md"),
        # A folder of that name is not a README.
        (["README.md/notes.txt"], None),
        ([], None),
    ],
)
async def test_where_the_readme_is(ws, repo: FakeRepo, files: list[str], path: str | None) -> None:
    del repo.files["v1.2.0"]["README.md"]
    repo.files["v1.2.0"].update(dict.fromkeys(files, b"text"))
    found = await readme(ws)
    assert (found and found["path"]) == path


async def test_readme_of_the_default_branch_without_a_release(
    hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str
) -> None:
    gitea.add(FakeRepo("owner", "example")).set_branch(
        "main", {**integration_files("example"), "README.md": b"# Next"}, "a" * 40
    )
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/readme", "integration_id": EXAMPLE_ID})
    found = (await client.receive_json())["result"]["readme"]
    assert found["text"] == "# Next"
    assert found["files_url"] == f"{BASE_URL}/owner/example/src/branch/main/"


async def test_readme_errors(ws, repo: FakeRepo, gitea: FakeGitea, monkeypatch: pytest.MonkeyPatch) -> None:
    unknown = await ws("readme", integration_id="nowhere#nothing")
    assert unknown["error"]["code"] == "not_found"

    repo.files["v1.2.0"]["README.md"] = b"x" * (MAX_README_BYTES + 1)
    assert (await ws("readme"))["error"]["code"] == "readme_failed"

    gitea.fail_with = GiteaConnectionError("Could not reach Gitea")
    assert (await ws("readme"))["error"] == {"code": "readme_failed", "message": "Could not reach Gitea"}
    gitea.fail_with = None

    async def never_answers(*args: object) -> list:
        raise TimeoutError

    monkeypatch.setattr(gitea, "list_directory", never_answers)
    assert "does not answer" in (await ws("readme"))["error"]["message"]


@pytest.mark.parametrize(
    ("source", "ref"),
    [
        ("/docs/my panel.png", "v1.2.0"),
        (f"{BASE_URL}/owner/example/raw/branch/main/docs/my%20panel.png", "main"),
        (f"{BASE_URL}/Owner/Example/src/tag/v1.2.0/docs/my%20panel.png?raw=1", "v1.2.0"),
    ],
)
async def test_images_of_the_repository(ws, repo: FakeRepo, gitea: FakeGitea, source: str, ref: str) -> None:
    repo.files[ref]["docs/my panel.png"] = PNG
    gitea.calls.clear()
    assert await image(ws, source) == "data:image/png;base64," + base64.b64encode(PNG).decode()
    [(_owner, _name, path, read_at)] = file_reads(gitea)
    assert (path, read_at) == ("docs/my panel.png", ref)


@pytest.mark.parametrize(
    "source",
    [
        "https://img.shields.io/badge/a-b-blue.png",
        "https://raw.githubusercontent.com/owner/example/main/a.png",
        # Another repository on the same server, even though the token can read it.
        f"{BASE_URL}/owner/other/raw/branch/main/a.png",
        "/../../../user",
        "/docs/../../a.png",
        "//a.png",
        "/",
        "",
        "a.png",
        "http://[bad",
        f"{BASE_URL}/owner/example/raw/branch/main/%2e%2e/%2e%2e/user",
    ],
)
async def test_other_images_are_never_fetched(ws, gitea: FakeGitea, source: str) -> None:
    gitea.calls.clear()
    assert await image(ws, source) is None
    assert gitea.calls == []


async def test_images_that_cannot_be_shown(ws, repo: FakeRepo, gitea: FakeGitea) -> None:
    files = repo.files["v1.2.0"]
    files["page.png"] = b"<html><script>alert(1)</script></html>"
    files["large.png"] = PNG + b"x" * MAX_README_IMAGE_BYTES
    assert await image(ws, "/page.png") is None
    assert await image(ws, "/large.png") is None
    assert await image(ws, "/missing.png") is None
    gitea.fail_with = GiteaConnectionError("Could not reach Gitea")
    assert await image(ws, "/page.png") is None
    response = await ws("readme/image", integration_id="nowhere#nothing", source="/a.png")
    assert response["result"] == {"image": None}


def test_image_types() -> None:
    assert image_type(PNG) == "image/png"
    assert image_type(b"\xff\xd8\xff\xe0") == "image/jpeg"
    assert image_type(b"GIF89a") == "image/gif"
    assert image_type(b"RIFF\0\0\0\0WEBPVP8 ") == "image/webp"
    assert image_type(SVG) == "image/svg+xml"
    assert image_type(b"version https://git-lfs.github.com/spec/v1") is None
    assert image_type(b"") is None


async def test_files_url(hass: HomeAssistant) -> None:
    session = async_get_clientsession(hass)
    gitea = GiteaClient(session, "https://git.example.com", "t")
    github = GitHubClient(session, "t")
    assert (
        gitea.files_url("https://git.example.com/o/r", "v1", is_branch=False)
        == "https://git.example.com/o/r/src/tag/v1/"
    )
    assert gitea.files_url("https://git.example.com/o/r", "fix/a b", is_branch=True).endswith("/src/branch/fix/a%20b/")
    assert github.files_url("https://github.com/o/r", "v1", is_branch=False) == "https://github.com/o/r/blob/v1/"
