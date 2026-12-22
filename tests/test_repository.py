"""Repository discovery, metadata validation and version handling."""

import json
from unittest.mock import patch

from awesomeversion import AwesomeVersionException
import pytest

from custom_components.gitea_marketplace.api import GiteaError
from custom_components.gitea_marketplace.const import (
    REF_TYPE_BRANCH,
    REF_TYPE_RELEASE,
    REF_TYPE_TAG,
)
from custom_components.gitea_marketplace.models import (
    AvailableRef,
    InstallRecord,
    Release,
)
from custom_components.gitea_marketplace.repository import (
    InvalidMetadataError,
    RepositoryScanner,
    async_check_repository_access,
    development_version,
    is_valid_domain,
    parse_hacs_json,
    parse_manifest,
    pending_update,
)
from custom_components.gitea_marketplace.version import (
    is_at_least,
    is_newer,
    pick_latest,
    sort_newest_first,
    version_from_tag,
)

from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, manifest


def scanner(gitea: FakeGitea) -> RepositoryScanner:
    return RepositoryScanner(gitea, INSTANCE, "entry")  # type: ignore[arg-type]


def release(tag: str, prerelease: bool = False, is_release: bool = True) -> Release:
    return Release(
        tag=tag,
        version=version_from_tag(tag),
        name=tag,
        body="",
        url=None,
        published_at=None,
        prerelease=prerelease,
        is_release=is_release,
    )


# ----------------------------------------------------------------------
# Versions
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tag", "version"),
    [("v1.2.0", "1.2.0"), ("1.2.0", "1.2.0"), ("V2.0.0", "2.0.0"), ("very-old", "very-old"), ("v", "v")],
)
def test_version_from_tag(tag: str, version: str) -> None:
    assert version_from_tag(tag) == version


def test_version_comparison() -> None:
    assert is_newer("1.3.0", "1.2.0")
    assert is_newer("v1.10.0", "1.9.0")
    assert not is_newer("1.2.0", "1.2.0")
    assert not is_newer("1.1.0", "1.2.0")
    assert not is_newer("main@abc1234", "1.2.0")
    assert is_newer("2.0.0", "2.0.0b1")


def test_minimum_home_assistant_version() -> None:
    assert is_at_least("2026.11.0", "2026.10.2")
    assert not is_at_least("2026.10.0", "2026.11.0")
    assert is_at_least("2026.11.0", "not a version")


def test_pick_latest_prefers_stable_by_version() -> None:
    releases = [release("v1.10.0"), release("v2.0.0b1", prerelease=True), release("v1.9.0")]
    assert pick_latest(releases, include_prereleases=False).tag == "v1.10.0"
    assert pick_latest(releases, include_prereleases=True).tag == "v2.0.0b1"


def test_pick_latest_ignores_plain_tags() -> None:
    assert pick_latest([release("v3.0.0", is_release=False)], include_prereleases=False) is None


# ----------------------------------------------------------------------
# Metadata
# ----------------------------------------------------------------------


@pytest.mark.parametrize("domain", ["example", "example_integration", "abc123"])
def test_valid_domains(domain: str) -> None:
    assert is_valid_domain(domain)


@pytest.mark.parametrize("domain", ["", "Example", "_example", "example_", "ex__ample", "../evil", "ex-ample", None])
def test_invalid_domains(domain) -> None:
    assert not is_valid_domain(domain)


def test_manifest_validation() -> None:
    assert parse_manifest(manifest("example"), "example")["domain"] == "example"
    with pytest.raises(InvalidMetadataError):
        parse_manifest(manifest("example"), "other")
    with pytest.raises(InvalidMetadataError):
        parse_manifest(b"{not json", None)
    with pytest.raises(InvalidMetadataError):
        parse_manifest(json.dumps({"domain": "example", "name": "Example"}).encode(), None)
    with pytest.raises(InvalidMetadataError):
        parse_manifest(b"[]", None)


def test_hacs_json() -> None:
    assert parse_hacs_json(None).content_in_root is False
    hacs = parse_hacs_json(
        json.dumps({"name": "Thing", "zip_release": True, "filename": "thing.zip", "country": "NO"}).encode()
    )
    assert hacs.zip_release and hacs.filename == "thing.zip" and hacs.name == "Thing"
    with pytest.raises(InvalidMetadataError):
        parse_hacs_json(json.dumps({"zip_release": True}).encode())
    with pytest.raises(InvalidMetadataError):
        parse_hacs_json(json.dumps({"content_in_root": "yes"}).encode())


# ----------------------------------------------------------------------
# Scanning
# ----------------------------------------------------------------------


async def test_single_integration_from_latest_release() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example", "1.3.0-dev"), "c" * 40)
    repo.add_release("v1.2.0", integration_files("example", "1.2.0"), body="First")
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"), body="Fixed sensor availability")

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert result is not None
    assert result.id == f"{INSTANCE}/owner/example"
    assert [item.domain for item in result.integrations] == ["example"]
    assert result.available == AvailableRef("v1.3.0", REF_TYPE_RELEASE, "1.3.0")
    assert result.latest_release.body == "Fixed sensor availability"
    # The releases settle the version, so the tags and the branch are not read.
    assert result.tags is None
    assert not {"list_tags", "get_branch"} & {name for name, _ in gitea.calls}


async def test_multiple_integrations_in_one_repository() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "bundle"))
    files = {
        **integration_files("integration_one"),
        **integration_files("integration_two"),
        **integration_files("integration_three"),
        "README.md": b"readme",
    }
    repo.set_branch("main", files, "a" * 40)

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert sorted(item.domain for item in result.integrations) == [
        "integration_one",
        "integration_three",
        "integration_two",
    ]


async def test_invalid_integrations_are_skipped() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "mixed"))
    files = {
        **integration_files("good"),
        # Domain doesn't match the directory.
        "custom_components/wrong/manifest.json": manifest("other"),
        # Malformed manifest.
        "custom_components/broken/manifest.json": b"{",
    }
    repo.set_branch("main", files, "a" * 40)

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert [item.domain for item in result.integrations] == ["good"]


async def test_repository_without_integrations_is_not_listed() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "website"))
    repo.set_branch("main", {"index.html": b"<html>"}, "a" * 40)
    scan = scanner(gitea)

    assert await scan.async_scan(repo.as_json(), include_prereleases=False) is None

    # Not read again until Gitea reports a change.
    gitea.calls.clear()
    assert await scan.async_scan(repo.as_json(), include_prereleases=False) is None
    assert gitea.calls == []


async def test_contents_are_cached_per_ref() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("v1.0.0", integration_files("example"))
    scan = scanner(gitea)
    await scan.async_scan(repo.as_json(), include_prereleases=False)

    gitea.calls.clear()
    await scan.async_scan(repo.as_json(), include_prereleases=False)

    assert not [call for call in gitea.calls if call[0] in ("get_file", "list_directory")]


async def test_content_in_root() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "rooted"))
    files = {**integration_files("rooted", root=""), "hacs.json": b'{"name": "Rooted", "content_in_root": true}'}
    repo.set_branch("main", files, "a" * 40)

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert result.integrations[0].domain == "rooted"
    assert result.integrations[0].path == ""
    assert result.display_name == "Rooted"


async def test_no_releases_offers_default_branch_as_development() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "1234567890abcdef")
    repo.tags = ["v0.1.0"]  # a tag without a release is not enough

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert result.available == AvailableRef("main", REF_TYPE_BRANCH, "main@1234567")
    assert result.available.is_development


async def test_hide_default_branch() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", {**integration_files("example"), "hacs.json": b'{"hide_default_branch": true}'}, "a" * 40)

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)

    assert result is not None
    assert result.available is None


async def test_prerelease_detection() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("1.0.0", integration_files("example", "1.0.0"))
    repo.add_release("1.1.0b1", integration_files("example", "1.1.0b1"), prerelease=True)

    stable = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=False)
    beta = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=True)

    assert stable.available.version == "1.0.0"
    assert beta.available.version == "1.1.0b1"


async def test_draft_releases_are_ignored() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("1.0.0", integration_files("example"))
    repo.add_release("2.0.0", integration_files("example"), draft=True)

    result = await scanner(gitea).async_scan(repo.as_json(), include_prereleases=True)

    assert result.available.version == "1.0.0"


async def test_ref_preferences() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.set_branch("develop", integration_files("example"), "d" * 40)
    repo.add_release("v1.0.0", integration_files("example"))
    repo.files["v0.9.0"] = integration_files("example")
    repo.tags.append("v0.9.0")

    on_branch = await scanner(gitea).async_scan(repo.as_json(), False, ref_preference="develop", manual=True)
    on_tag = await scanner(gitea).async_scan(repo.as_json(), False, ref_preference="v0.9.0", manual=True)

    assert on_branch.available == AvailableRef("develop", REF_TYPE_BRANCH, f"develop@{'d' * 7}")
    assert on_tag.available == AvailableRef("v0.9.0", REF_TYPE_TAG, "0.9.0")


async def test_archived_repositories_only_when_added_by_hand() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "old", archived=True))
    repo.set_branch("main", integration_files("old"), "a" * 40)

    assert await scanner(gitea).async_scan(repo.as_json(), False) is None
    assert await scanner(gitea).async_scan(repo.as_json(), False, manual=True) is not None


# ----------------------------------------------------------------------
# Update detection
# ----------------------------------------------------------------------


def record(version: str, ref: str, ref_type: str = REF_TYPE_RELEASE) -> InstallRecord:
    return InstallRecord(
        domain="example",
        repository="owner/example",
        repository_id=f"{INSTANCE}/owner/example",
        instance=INSTANCE,
        installed_version=version,
        installed_ref=ref,
        ref_type=ref_type,
        installed_at="2026-11-27T00:00:00Z",
    )


async def test_pending_update() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "b" * 40)
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    scanned = await scanner(gitea).async_scan(repo.as_json(), False)

    assert pending_update(record("1.2.0", "v1.2.0"), scanned)
    assert not pending_update(record("1.3.0", "v1.3.0"), scanned)
    # Never a downgrade.
    assert not pending_update(record("1.4.0", "v1.4.0"), scanned)
    # A branch install doesn't jump to a release.
    assert not pending_update(record("main@aaaaaaa", "main", REF_TYPE_BRANCH), scanned)


async def test_branch_install_sees_new_commits() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "b" * 40)
    scanned = await scanner(gitea).async_scan(repo.as_json(), False)

    assert pending_update(record("main@aaaaaaa", "main", REF_TYPE_BRANCH), scanned)
    assert not pending_update(record(f"main@{'b' * 7}", "main", REF_TYPE_BRANCH), scanned)


# ----------------------------------------------------------------------
# Edge cases
# ----------------------------------------------------------------------


class _Unorderable:
    """A parsed version that refuses every comparison, as mixed version schemes can."""

    def _refuse(self, other: object) -> bool:
        raise AwesomeVersionException("can't compare")

    __gt__ = __ge__ = __lt__ = __le__ = _refuse


def test_versions_that_cannot_be_compared() -> None:
    with patch("custom_components.gitea_marketplace.version._parse", return_value=_Unorderable()):
        # Never an update, never a block, and Gitea's order is kept.
        assert not is_newer("2.0.0", "1.0.0")
        assert is_at_least("2026.11.0", "2026.12.0")
        releases = [release("v1.0.0"), release("v2.0.0")]
        assert sort_newest_first(releases) == releases


def test_version_that_cannot_be_parsed() -> None:
    with patch(
        "custom_components.gitea_marketplace.version.AwesomeVersion", side_effect=AwesomeVersionException("bad")
    ):
        assert not is_newer("2.0.0", "1.0.0")


def test_more_invalid_metadata() -> None:
    with pytest.raises(InvalidMetadataError, match="invalid domain"):
        parse_manifest(json.dumps({"domain": "Not-Valid", "name": "X", "version": "1.0.0"}).encode(), None)
    with pytest.raises(InvalidMetadataError, match="not valid JSON"):
        parse_hacs_json(b"{not json")
    with pytest.raises(InvalidMetadataError, match="not a JSON object"):
        parse_hacs_json(b"[]")
    with pytest.raises(InvalidMetadataError, match="must be text"):
        parse_hacs_json(json.dumps({"name": 3}).encode())


def test_development_version_without_a_commit() -> None:
    assert development_version("main", None) == "main"
    assert development_version("main", "abcdef0123") == "main@abcdef0"


def test_pending_update_without_a_repository() -> None:
    assert not pending_update(record("1.0.0", "v1.0.0"), None)


async def test_empty_repository_is_not_listed() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "empty"))
    assert await scanner(gitea).async_scan({**repo.as_json(), "empty": True}, False) is None


async def test_ref_preference_for_a_release_and_a_repository_without_commits() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("v1.0.0", integration_files("example"))
    repo.add_release("v1.1.0", integration_files("example", "1.1.0"))

    pinned = await scanner(gitea).async_scan(repo.as_json(), False, ref_preference="v1.0.0", manual=True)
    assert pinned.available == AvailableRef("v1.0.0", REF_TYPE_RELEASE, "1.0.0")

    # No releases and no commit on the default branch: nothing to install, nothing listed.
    bare = gitea.add(FakeRepo("owner", "bare"))
    assert await scanner(gitea).async_scan(bare.as_json(), False) is None


async def test_files_and_folders_without_a_manifest_are_skipped() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "example"))
    files = integration_files("example")
    files["custom_components/README.md"] = b"Not an integration"
    files["custom_components/empty/__init__.py"] = b""
    repo.set_branch("main", files, "a" * 40)

    scanned = await scanner(gitea).async_scan(repo.as_json(), False)

    assert [integration.domain for integration in scanned.integrations] == ["example"]


async def test_repository_the_account_may_not_read() -> None:
    gitea = FakeGitea()
    repo = gitea.add(FakeRepo("owner", "secret"))
    with (
        patch.object(gitea, "get_repository", return_value={**repo.as_json(), "permissions": {"pull": False}}),
        pytest.raises(GiteaError, match="may not read"),
    ):
        await async_check_repository_access(gitea, "owner", "secret")  # type: ignore[arg-type]
