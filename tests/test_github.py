"""GitHub API client: what differs from Gitea, and file links."""

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.gitea_marketplace.api import (
    GiteaAuthError,
    GiteaConnectionError,
    GiteaNotFoundError,
    GiteaRateLimitError,
    GiteaResponseError,
)
from custom_components.gitea_marketplace.check import CURRENT_CHECK, ManualCheck
from custom_components.gitea_marketplace.github import GitHubClient, github_file

API = "https://api.github.com"
TOKEN = "github-secret"


@pytest.fixture
async def client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> GitHubClient:
    return GitHubClient(async_get_clientsession(hass), TOKEN)


@pytest.fixture(autouse=True)
def no_sleep():
    with patch("custom_components.gitea_marketplace.api.asyncio.sleep", new=AsyncMock()) as sleep:
        yield sleep


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/o/r/blob/main/blueprints/a.yaml", ("o", "r", "main", "blueprints/a.yaml")),
        ("https://github.com/o/r/raw/v1.0/a.yaml", ("o", "r", "v1.0", "a.yaml")),
        ("https://raw.githubusercontent.com/o/r/main/a/b.yaml", ("o", "r", "main", "a/b.yaml")),
        ("https://raw.githubusercontent.com/o/r/refs/heads/dev/a.yaml", ("o", "r", "dev", "a.yaml")),
        ("https://github.com/o/r/tree/main/a", None),
        ("https://github.com/o/r", None),
        ("https://raw.githubusercontent.com/o/r/main", None),
        ("http://github.com/o/r/blob/main/a.yaml", None),
        ("https://gist.github.com/o/abc", None),
        ("https://gitea.example.com/o/r/src/branch/main/a.yaml", None),
    ],
)
def test_github_file(url: str, expected: tuple | None) -> None:
    assert github_file(url) == expected


async def test_headers_and_user(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", json={"login": "octo"})
    assert (await client.get_user())["login"] == "octo"
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == f"Bearer {TOKEN}"
    assert headers["Accept"] == "application/vnd.github+json"
    assert client.base_url == "https://github.com"
    assert client.forge == "GitHub"
    assert client.file_from_url("https://github.com/o/r/blob/main/a.yaml") == ("o", "r", "main", "a.yaml")


async def test_rejected_token_names_github(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", status=401)
    with pytest.raises(GiteaAuthError, match="GitHub rejected"):
        await client.get_user()


async def test_paging_uses_per_page(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user/repos", json=[{"full_name": "o/r"}])
    assert await client.list_repositories() == [{"full_name": "o/r"}]
    _, url, _, _ = aioclient_mock.mock_calls[0]
    assert url.query["per_page"] == "50"
    assert "limit" not in url.query
    # GitHub can't list every public repository.
    assert await client.list_public_repositories() == []


async def test_branch_commit_id(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/o/r/branches/main", json={"name": "main", "commit": {"sha": "abc123"}})
    branch = await client.get_branch("o", "r", "main")
    assert branch["commit"]["id"] == "abc123"


async def test_raw_file(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/o/r/contents/custom_components/x/manifest.json", text="{}")
    assert await client.get_file("o", "r", "custom_components/x/manifest.json", "main") == b"{}"
    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert url.query["ref"] == "main"
    assert headers["Accept"] == "application/vnd.github.raw"
    assert await client.get_file("o", "r", "custom_components/x/manifest.json", "main", max_bytes=10) == b"{}"


async def test_missing_raw_file(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/o/r/contents/hacs.json", status=404)
    assert await client.get_file("o", "r", "hacs.json", "main") is None


async def test_rate_limit_is_reported(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", status=403, headers={"X-RateLimit-Remaining": "0"})
    with pytest.raises(GiteaRateLimitError):
        await client.get_user()


async def test_rate_limit_ends_a_manual_check(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", status=403, headers={"X-RateLimit-Remaining": "0"})
    check = ManualCheck()
    token = CURRENT_CHECK.set(check)
    try:
        for _ in range(2):
            with pytest.raises(GiteaRateLimitError):
                await client.get_user()
    finally:
        CURRENT_CHECK.reset(token)
    assert aioclient_mock.call_count == 1


async def test_archive_download(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/o/r/zipball/v1.0", content=b"zip-bytes")
    assert await client.download_archive("o", "r", "v1.0", 100) == b"zip-bytes"
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == f"Bearer {TOKEN}"


async def test_archive_download_fails(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/o/r/zipball/v1.0", exc=TimeoutError)
    with pytest.raises(GiteaConnectionError):
        await client.download_archive("o", "r", "v1.0", 100)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/repos/o/r/zipball/v2.0", status=404)
    with pytest.raises(GiteaNotFoundError):
        await client.download_archive("o", "r", "v2.0", 100)


async def test_release_asset_download(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    asset_url = f"{API}/repos/o/r/releases/assets/7"
    aioclient_mock.get(
        f"{API}/repos/o/r/releases/tags/v1.0",
        json={"assets": [{"name": "x.zip", "url": asset_url, "browser_download_url": "https://github.com/x.zip"}]},
    )
    aioclient_mock.get(asset_url, content=b"asset")
    assert await client.download_release_asset("o", "r", "v1.0", "x.zip", 100) == b"asset"
    _, _, _, headers = aioclient_mock.mock_calls[1]
    assert headers["Accept"] == "application/octet-stream"


async def test_release_asset_problems(client: GitHubClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{API}/repos/o/r/releases/tags/v1.0",
        json={"assets": [{"name": "x.zip", "url": "https://elsewhere.example.com/x.zip"}]},
    )
    with pytest.raises(GiteaNotFoundError):
        await client.download_release_asset("o", "r", "v1.0", "y.zip", 100)
    with pytest.raises(GiteaResponseError):
        await client.download_release_asset("o", "r", "v1.0", "x.zip", 100)
