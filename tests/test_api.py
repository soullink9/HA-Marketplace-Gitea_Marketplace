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
    GiteaPermissionError,
    GiteaRateLimitError,
    GiteaRedirectError,
    GiteaResponseError,
    instance_id,
    normalize_base_url,
)
from custom_components.gitea_marketplace.check import CURRENT_CHECK, ManualCheck
from custom_components.gitea_marketplace.const import MAX_RETRIES, PAGE_SIZE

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


@pytest.mark.parametrize(
    ("status", "error"),
    [(403, GiteaPermissionError), (404, GiteaNotFoundError), (418, GiteaResponseError)],
)
async def test_error_statuses(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker, status: int, error: type[Exception]
) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo", status=status)
    with pytest.raises(error):
        await client.get_repository("owner", "repo")


async def test_invalid_json(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", text="<html>not json</html>")
    with pytest.raises(GiteaResponseError, match="invalid JSON"):
        await client.get_user()


async def test_json_that_is_not_an_object(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user", json=["not", "an", "object"])
    with pytest.raises(GiteaResponseError, match="no JSON object"):
        await client.get_user()


async def test_paged_list_with_invalid_json(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user/repos?page=1", text="<html>not json</html>")
    with pytest.raises(GiteaResponseError, match="invalid JSON"):
        await client.list_repositories()


async def test_paged_list_that_is_not_a_list(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/user/repos?page=1", json={"ok": True, "data": "nothing"})
    with pytest.raises(GiteaResponseError, match="unexpected list"):
        await client.list_repositories()


async def test_directory_that_is_a_file(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/contents/hacs.json?ref=main", json={"type": "file"})
    assert await client.list_directory("owner", "repo", "hacs.json", "main") == []


async def test_file_larger_than_allowed(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/raw/hacs.json?ref=main", content=b"x" * 100)
    with pytest.raises(GiteaResponseError, match="larger than allowed"):
        await client.get_file("owner", "repo", "hacs.json", "main", max_bytes=10)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/repos/owner/repo/raw/hacs.json?ref=main", content=b"{}")
    assert await client.get_file("owner", "repo", "hacs.json", "main") == b"{}"


async def test_declared_length_larger_than_allowed(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{API}/repos/owner/repo/archive/main.zip", content=b"x" * 100, headers={"Content-Length": "100"}
    )
    with pytest.raises(GiteaResponseError, match="larger than allowed"):
        await client.download_archive("owner", "repo", "main", 10)


async def test_release_without_the_attachment(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/releases/tags/v1.0.0", json={"assets": [{"name": "other.zip"}]})
    with pytest.raises(GiteaNotFoundError, match="no attachment named thing.zip"):
        await client.download_release_asset("owner", "repo", "v1.0.0", "thing.zip", 1024)


async def test_attachment_without_a_download_url(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{API}/repos/owner/repo/releases/tags/v1.0.0", json={"assets": [{"name": "thing.zip"}]})
    with pytest.raises(GiteaResponseError, match="no download URL"):
        await client.download_release_asset("owner", "repo", "v1.0.0", "thing.zip", 1024)


async def test_attachment_download_fails(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{API}/repos/owner/repo/releases/tags/v1.0.0",
        json={"assets": [{"name": "thing.zip", "browser_download_url": f"{BASE_URL}/owner/repo/thing.zip"}]},
    )
    aioclient_mock.get(f"{BASE_URL}/owner/repo/thing.zip", exc=aiohttp.ClientConnectionError("down"))
    with pytest.raises(GiteaConnectionError, match="Could not download"):
        await client.download_release_asset("owner", "repo", "v1.0.0", "thing.zip", 1024)


async def test_unchanged_answer_is_reused(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    """The second request asks "changed since?"; a 304 reuses the kept answer."""
    statuses = iter([200, 304])

    async def answer(method, url, data):
        if next(statuses) == 304:
            return AiohttpClientMockResponse(method, url, status=304)
        return AiohttpClientMockResponse(
            method,
            url,
            json=[{"name": "v1.0"}],
            headers={"ETag": '"abc"', "Last-Modified": "Sat, 19 Dec 2026 10:00:00 GMT", "X-Total-Count": "1"},
        )

    aioclient_mock.get(f"{API}/repos/o/r/tags", side_effect=answer)
    assert await client.list_tags("o", "r") == [{"name": "v1.0"}]
    assert await client.list_tags("o", "r") == [{"name": "v1.0"}]
    first, second = (call[3] for call in aioclient_mock.mock_calls)
    assert "If-None-Match" not in first
    assert second["If-None-Match"] == '"abc"'
    assert second["If-Modified-Since"] == "Sat, 19 Dec 2026 10:00:00 GMT"


async def test_changed_answer_replaces_the_kept_one(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    versions = iter([(b"one", '"1"'), (b"two", '"2"'), (b"three", None)])

    async def answer(method, url, data):
        body, etag = next(versions)
        return AiohttpClientMockResponse(method, url, text=body.decode(), headers={"ETag": etag} if etag else {})

    aioclient_mock.get(f"{API}/repos/o/r/raw/a.yaml", side_effect=answer)
    assert await client.get_file("o", "r", "a.yaml", "main") == b"one"
    assert await client.get_file("o", "r", "a.yaml", "main") == b"two"
    assert aioclient_mock.mock_calls[1][3]["If-None-Match"] == '"1"'
    # Without a validator nothing is kept, so nothing is asked next time.
    assert await client.get_file("o", "r", "a.yaml", "main") == b"three"
    assert client._validated_bytes == 0


async def test_kept_answers_are_bounded(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    for name in ("a", "b", "c", "big"):
        body = "x" * (2000 if name == "big" else 400)
        aioclient_mock.get(f"{API}/repos/o/r/raw/{name}", text=body, headers={"ETag": f'"{name}"'})
    with (
        patch("custom_components.gitea_marketplace.api.VALIDATED_CACHE_MAX_BYTES", 1000),
        patch("custom_components.gitea_marketplace.api.VALIDATED_CACHE_MAX_ANSWER_BYTES", 1500),
    ):
        for name in ("a", "b", "c", "big"):
            await client.get_file("o", "r", name, "main")
    # "a" went first; "big" is never kept.
    assert [key[0].rsplit("/", 1)[1] for key in client._validated] == ["b", "c"]
    assert client._validated_bytes == 800


async def test_manual_check_does_not_wait_out_a_rate_limit(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker, no_sleep: AsyncMock
) -> None:
    """During a check from the panel the first 429 ends this client's requests."""
    aioclient_mock.get(f"{API}/user", status=429, headers={"Retry-After": "60"})
    aioclient_mock.get(f"{API}/repos/o/r", json={"full_name": "o/r"})
    check = ManualCheck()
    token = CURRENT_CHECK.set(check)
    try:
        with pytest.raises(GiteaRateLimitError):
            await client.get_user()
        assert aioclient_mock.call_count == 1
        no_sleep.assert_not_awaited()
        # Later requests in the same check don't reach the server at all.
        with pytest.raises(GiteaRateLimitError):
            await client.get_repository("o", "r")
        assert aioclient_mock.call_count == 1
    finally:
        CURRENT_CHECK.reset(token)
    # Outside the check the client works as before.
    assert (await client.get_repository("o", "r"))["full_name"] == "o/r"


async def test_manual_check_gives_up_on_a_silent_server(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker, no_sleep: AsyncMock, hass: HomeAssistant
) -> None:
    """No second try, and after two silent requests in a row no further requests; other servers go on."""
    aioclient_mock.get(f"{API}/repos/o/r", exc=TimeoutError())
    aioclient_mock.get("https://other.example.com/api/v1/user", json={"login": "x"})
    other = GiteaClient(async_get_clientsession(hass), "https://other.example.com", TOKEN)
    token = CURRENT_CHECK.set(ManualCheck())
    try:
        for calls in (1, 2, 2):
            with pytest.raises(GiteaConnectionError):
                await client.get_repository("o", "r")
            assert aioclient_mock.call_count == calls
        no_sleep.assert_not_awaited()
        assert (await other.get_user())["login"] == "x"
    finally:
        CURRENT_CHECK.reset(token)
    # The scheduled check still tries again.
    aioclient_mock.mock_calls.clear()
    with pytest.raises(GiteaConnectionError):
        await client.get_repository("o", "r")
    assert len(aioclient_mock.mock_calls) == MAX_RETRIES


async def test_manual_check_keeps_a_server_that_answers_other_requests(
    client: GiteaClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """One slow repository between answers doesn't write off its server."""
    aioclient_mock.get(f"{API}/repos/o/slow", exc=TimeoutError())
    aioclient_mock.get(f"{API}/user", json={"login": "x"})
    token = CURRENT_CHECK.set(ManualCheck())
    try:
        for _ in range(3):
            with pytest.raises(GiteaConnectionError):
                await client.get_repository("o", "slow")
            assert (await client.get_user())["login"] == "x"
    finally:
        CURRENT_CHECK.reset(token)


async def test_answer_that_stops_halfway(client: GiteaClient, aioclient_mock: AiohttpClientMocker) -> None:
    """It is reported like any other connection problem, so a sync skips only that repository."""
    aioclient_mock.get(f"{API}/user", json={"login": "x"})
    with (
        patch.object(AiohttpClientMockResponse, "read", side_effect=TimeoutError),
        pytest.raises(GiteaConnectionError),
    ):
        await client.get_user()
