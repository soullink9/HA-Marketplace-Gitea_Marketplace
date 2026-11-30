"""Gitea API client: authentication, paging, errors, retries and downloads."""

from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.gitea_marketplace.api import (
    GiteaAuthError,
    GiteaClient,
    GiteaConnectionError,
    GiteaNotFoundError,
    GiteaRateLimitError,
    GiteaRedirectError,
    GiteaResponseError,
    instance_id,
    normalize_base_url,
)
from custom_components.gitea_marketplace.const import PAGE_SIZE

from .fake_gitea import BASE_URL, TOKEN

API = f"{BASE_URL}/api/v1"


@pytest.fixture
async def client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> GiteaClient:
    return GiteaClient(async_get_clientsession(hass), BASE_URL, TOKEN)


@pytest.fixture(autouse=True)
def no_sleep():
    """Retries wait with asyncio.sleep; tests don't."""
    with patch("custom_components.gitea_marketplace.api.asyncio.sleep", new=AsyncMock()) as sleep:
        yield sleep


def test_base_url_forms() -> None:
    assert normalize_base_url("https://gitea.example.com/") == "https://gitea.example.com"
    assert normalize_base_url("https://gitea.example.com/api/v1/") == "https://gitea.example.com"
    assert normalize_base_url(" https://example.com/git ") == "https://example.com/git"
    assert instance_id("https://Gitea.Example.com:3000/git/") == "gitea.example.com:3000/git"
    assert instance_id("https://gitea.example.com") == "gitea.example.com"


async def test_successful_authentication(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", json={"login": "homeassistant"})
    user = await client.get_user()
    assert user["login"] == "homeassistant"
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == f"token {TOKEN}"


async def test_invalid_credentials(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", status=401)
    with pytest.raises(GiteaAuthError) as err:
        await client.get_user()
    assert TOKEN not in str(err.value)


async def test_redirect_is_not_followed(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    """A redirect (http to https, say) fails as a connection problem instead of being followed."""
    aioclient_mock.get(f"{API}/user", status=301, headers={"Location": "https://elsewhere.example.com/api/v1/user"})
    with pytest.raises(GiteaRedirectError) as err:
        await client.get_user()
    assert isinstance(err.value, GiteaConnectionError)
    assert len(aioclient_mock.mock_calls) == 1


async def test_repository_discovery_with_pagination(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    first = [{"full_name": f"owner/repo{i}"} for i in range(PAGE_SIZE)]
    second = [{"full_name": "owner/last"}]
    total = {"X-Total-Count": str(PAGE_SIZE + 1)}
    aioclient_mock.get(f"{API}/user/repos?page=1", json=first, headers=total)
    aioclient_mock.get(f"{API}/user/repos?page=2", json=second, headers=total)

    repositories = await client.list_repositories()

    assert len(repositories) == PAGE_SIZE + 1
    assert repositories[-1]["full_name"] == "owner/last"
    assert aioclient_mock.call_count == 2


async def test_public_repository_discovery(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    # /repos/search wraps each page in {"ok": ..., "data": [...]}.
    first = {"ok": True, "data": [{"full_name": f"someone/repo{i}"} for i in range(PAGE_SIZE)]}
    second = {"ok": True, "data": [{"full_name": "someone/last"}]}
    aioclient_mock.get(f"{API}/repos/search?is_private=false&page=1", json=first)
    aioclient_mock.get(f"{API}/repos/search?is_private=false&page=2", json=second)

    repositories = await client.list_public_repositories()

    assert len(repositories) == PAGE_SIZE + 1
    assert repositories[-1]["full_name"] == "someone/last"


async def test_pagination_stops_at_total_count(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    page = [{"full_name": f"owner/repo{i}"} for i in range(PAGE_SIZE)]
    aioclient_mock.get(f"{API}/user/repos?page=1", json=page, headers={"X-Total-Count": str(PAGE_SIZE)})
    assert len(await client.list_repositories()) == PAGE_SIZE
    assert aioclient_mock.call_count == 1


async def test_release_and_tag_discovery(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{API}/repos/owner/repo/releases",
        json=[{"tag_name": "v1.1.0", "body": "Fixed sensor availability", "prerelease": False}],
    )
    aioclient_mock.get(f"{API}/repos/owner/repo/tags", json=[{"name": "v1.1.0"}, {"name": "1.0.0"}])

    releases = await client.list_releases("owner", "repo")
    tags = await client.list_tags("owner", "repo")

    assert releases[0]["body"] == "Fixed sensor availability"
    assert [tag["name"] for tag in tags] == ["v1.1.0", "1.0.0"]


async def test_missing_file_is_none(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/raw/hacs.json?ref=main", status=404)
    assert await client.get_file("owner", "repo", "hacs.json", "main") is None


async def test_missing_directory_is_empty(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/contents/custom_components?ref=main", status=404)
    assert await client.list_directory("owner", "repo", "custom_components", "main") == []


async def test_unavailable_repository(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/gone", status=404)
    with pytest.raises(GiteaNotFoundError):
        await client.get_repository("owner", "gone")


async def test_archive_download(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/archive/v1.0.0.zip", content=b"PK-archive")
    assert await client.download_archive("owner", "repo", "v1.0.0", 1024) == b"PK-archive"


async def test_archive_download_too_large(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/archive/main.zip", content=b"x" * 2048)
    with pytest.raises(GiteaResponseError):
        await client.download_archive("owner", "repo", "main", 1024)


async def test_release_asset_download(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    # Gitea's ROOT_URL may differ from the configured URL: only its path is used.
    aioclient_mock.get(
        f"{API}/repos/owner/repo/releases/tags/v1.0.0",
        json={
            "id": 7,
            "assets": [
                {
                    "id": 3,
                    "name": "thing.zip",
                    "browser_download_url": "http://internal:3000/owner/repo/releases/download/v1.0.0/thing.zip",
                }
            ],
        },
    )
    aioclient_mock.get(f"{BASE_URL}/owner/repo/releases/download/v1.0.0/thing.zip", content=b"PK-asset")

    data = await client.download_release_asset("owner", "repo", "v1.0.0", "thing.zip", 1024)

    assert data == b"PK-asset"
    _, url, _, headers = aioclient_mock.mock_calls[-1]
    assert str(url).startswith(BASE_URL)
    assert headers["Authorization"] == f"token {TOKEN}"


async def test_network_failure_is_retried_then_reported(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker, no_sleep: AsyncMock
) -> None:
    aioclient_mock.get(f"{API}/user", exc=aiohttp.ClientConnectionError("down"))
    with pytest.raises(GiteaConnectionError) as err:
        await client.get_user()
    assert aioclient_mock.call_count == 3
    assert no_sleep.await_count == 2
    assert TOKEN not in str(err.value)


async def test_server_error_is_retried(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", status=503)
    with pytest.raises(GiteaConnectionError):
        await client.get_user()
    assert aioclient_mock.call_count == 3


async def test_rate_limit_waits_for_retry_after(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker, no_sleep: AsyncMock
) -> None:
    aioclient_mock.get(f"{API}/user", status=429, headers={"Retry-After": "7"})
    with pytest.raises(GiteaRateLimitError):
        await client.get_user()
    assert aioclient_mock.call_count == 3
    no_sleep.assert_any_await(7)


async def test_rate_limit_recovers(
    hass: HomeAssistant, client: GiteaClient, aioclient_mock: AiohttpClientMocker
) -> None:
    responses = iter([429, 200])

    async def answer(method, url, data):
        status = next(responses)
        if status == 429:
            return AiohttpClientMockResponse(method, url, status=429, headers={"Retry-After": "1"})
        return AiohttpClientMockResponse(method, url, json={"login": "homeassistant"})

    aioclient_mock.get(f"{API}/user", side_effect=answer)
    user = await client.get_user()
    assert user["login"] == "homeassistant"
    assert aioclient_mock.call_count == 2
