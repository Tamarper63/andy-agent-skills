"""Tests for scripts/publish_release.py.

The release steps run against an in-memory stand-in for GitHub, so draft creation, upload, retry and
publication rules are checked without Git, the GitHub CLI or the network. The stand-in records every
change it receives; tests assert that a refused run changes nothing.

Run: python -m unittest tests.test_publish_release
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "publish_release.py"
_spec = importlib.util.spec_from_file_location("publish_release", SCRIPT)
release = importlib.util.module_from_spec(_spec)
sys.modules["publish_release"] = release
_spec.loader.exec_module(release)

COMMIT = "a" * 40
OTHER_COMMIT = "b" * 40


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_manifests(root: Path, portable: object = "1.2.0", claude: object = "1.2.0") -> Path:
    """Write the two plugin manifests; a version of None leaves the field out."""
    for relative, version in (("plugin.json", portable), (".claude-plugin/plugin.json", claude)):
        data = {"name": "andy-agent-skills"}
        if version is not None:
            data["version"] = version
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(json.dumps(data), encoding="utf-8")
    return root


class FakeGitHub:
    """Holds releases and asset bytes the way the REST API reports them."""

    def __init__(self, tag_commits: dict[str, str] | None = None):
        self.tag_commits = dict(tag_commits or {"v1.2.0": COMMIT})
        self.releases: list[dict] = []
        self.blobs: dict[int, bytes] = {}
        self.changes: list[str] = []
        self.requests = 0
        self.next_id = 100

    def add_release(self, tag: str, draft: bool, assets: dict[str, bytes] | None = None,
                    prerelease: bool = False, states: dict[str, str] | None = None) -> dict:
        record = {"id": self._id(), "tag_name": tag, "draft": draft, "prerelease": prerelease, "assets": []}
        for name, data in (assets or {}).items():
            self._attach(record, name, data, (states or {}).get(name, "uploaded"))
        self.releases.append(record)
        return record

    def _id(self) -> int:
        self.next_id += 1
        return self.next_id

    def _attach(self, record: dict, name: str, data: bytes, state: str = "uploaded") -> None:
        asset_id = self._id()
        self.blobs[asset_id] = data
        record["assets"].append({"id": asset_id, "name": name, "state": state, "digest": f"sha256:{sha(data)}"})

    # GitHub protocol
    def list_releases(self) -> list[dict]:
        self.requests += 1
        return [dict(r, assets=list(r["assets"])) for r in self.releases]

    def tag_commit(self, tag: str) -> str | None:
        self.requests += 1
        return self.tag_commits.get(tag)

    def create_draft(self, tag: str, commit: str) -> dict:
        self.changes.append(f"create {tag}")
        return dict(self.add_release(tag, draft=True))

    def get_release(self, release_id: int) -> dict:
        return dict(next(r for r in self.releases if r["id"] == release_id))

    def download_asset(self, asset_id: int, destination: Path) -> None:
        destination.write_bytes(self.blobs[asset_id])

    def upload_asset(self, tag: str, path: Path) -> None:
        self.changes.append(f"upload {path.name}")
        record = next(r for r in self.releases if r["tag_name"] == tag)
        self._attach(record, path.name, path.read_bytes())

    def publish(self, release_id: int, make_latest: bool) -> dict:
        self.changes.append(f"publish {release_id} latest={make_latest}")
        record = next(r for r in self.releases if r["id"] == release_id)
        record["draft"] = False
        if make_latest:
            for other in self.releases:
                other["latest"] = other is record
        return dict(record)

    def latest_tag(self) -> str | None:
        return next((r["tag_name"] for r in self.releases if r.get("latest")), None)


class PublishTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archives = Path(tmp.name) / "archives"
        self.archives.mkdir()
        self.contents = {"alpha-skill.zip": b"alpha", "beta-skill.zip": b"beta"}
        for name, data in self.contents.items():
            (self.archives / name).write_bytes(data)
        self.github = FakeGitHub()
        self.sources = Path(tmp.name) / "source"

    def publish(self, tag: str = "v1.2.0", commit: str = COMMIT) -> str:
        """Publish tag from a checkout whose plugin manifests match it, as the tagged commit's should."""
        if not self.sources.exists():
            write_manifests(self.sources, tag[1:], tag[1:])
        return release.publish(self.github, tag, commit, self.archives, log=lambda _message: None,
                               root=self.sources)

    def assert_refused(self, fragment: str, tag: str = "v1.2.0", commit: str = COMMIT) -> None:
        before = list(self.github.changes)
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish(tag, commit)
        self.assertIn(fragment, str(caught.exception))
        self.assertFalse(any(change.startswith("publish") for change in self.github.changes[len(before):]))

    def published(self, tag: str = "v1.2.0") -> dict:
        return next(r for r in self.github.releases if r["tag_name"] == tag)

    def test_first_run_creates_uploads_and_publishes_as_latest(self) -> None:
        self.publish()
        record = self.published()
        self.assertFalse(record["draft"])
        self.assertEqual(sorted(a["name"] for a in record["assets"]), sorted(self.contents))
        self.assertEqual(self.github.latest_tag(), "v1.2.0")
        self.assertEqual(self.github.changes[0], "create v1.2.0")

    def test_rerun_after_publication_changes_nothing(self) -> None:
        self.publish()
        changes = list(self.github.changes)
        self.assertIn("already published with identical assets", self.publish())
        self.assertEqual(self.github.changes, changes)
        self.assertEqual(len([r for r in self.github.releases if r["tag_name"] == "v1.2.0"]), 1)

    def test_published_release_that_differs_is_not_modified(self) -> None:
        self.github.add_release("v1.2.0", draft=False, assets={"alpha-skill.zip": b"old"})
        self.assert_refused("alpha-skill.zip: asset content differs")
        self.assert_refused("already published but is not in the expected state; it was not modified")
        self.assertEqual(self.github.changes, [])

    def test_partial_draft_is_completed(self) -> None:
        self.github.add_release("v1.2.0", draft=True, assets={"alpha-skill.zip": b"alpha"})
        self.publish()
        self.assertEqual([c for c in self.github.changes if c.startswith("upload")], ["upload beta-skill.zip"])
        self.assertFalse(self.published()["draft"])
        self.assertNotIn("create v1.2.0", self.github.changes)

    def test_draft_with_different_asset_is_left_unpublished(self) -> None:
        self.github.add_release("v1.2.0", draft=True, assets={"alpha-skill.zip": b"tampered"})
        self.assert_refused("alpha-skill.zip: asset content differs")
        self.assertTrue(self.published()["draft"])
        self.assertEqual(self.github.changes, [])

    def test_draft_with_unexpected_asset_is_left_unpublished(self) -> None:
        self.github.add_release("v1.2.0", draft=True, assets={"notes.txt": b"x"})
        self.assert_refused("notes.txt: unexpected asset")

    def test_draft_with_incomplete_upload_is_left_unpublished(self) -> None:
        self.github.add_release("v1.2.0", draft=True, assets={"alpha-skill.zip": b"alpha"},
                                states={"alpha-skill.zip": "starter"})
        self.assert_refused("incomplete upload")

    def test_draft_with_duplicate_asset_names_is_left_unpublished(self) -> None:
        record = self.github.add_release("v1.2.0", draft=True, assets={"alpha-skill.zip": b"alpha"})
        self.github._attach(record, "alpha-skill.zip", b"alpha")
        self.assert_refused("2 assets share this name")

    def test_two_releases_for_one_tag(self) -> None:
        self.github.add_release("v1.2.0", draft=True)
        self.github.add_release("v1.2.0", draft=True)
        self.assert_refused("2 releases use tag v1.2.0")

    def test_missing_tag(self) -> None:
        self.github.tag_commits.clear()
        self.assert_refused("does not exist")
        self.assertEqual(self.github.changes, [])

    def test_moved_tag(self) -> None:
        self.assert_refused("not the validated commit", commit=OTHER_COMMIT)
        self.assertEqual(self.github.changes, [])

    def test_older_version_does_not_take_latest(self) -> None:
        self.github.tag_commits["v1.1.9"] = COMMIT
        newer = self.github.add_release("v1.2.0", draft=False)
        newer["latest"] = True
        self.publish("v1.1.9")
        self.assertFalse(self.published("v1.1.9")["draft"])
        self.assertEqual(self.github.latest_tag(), "v1.2.0")
        self.assertIn(f"publish {self.published('v1.1.9')['id']} latest=False", self.github.changes)

    # F03: stable release state
    def test_compatible_stable_draft_is_reused_and_published_as_stable(self) -> None:
        draft = self.github.add_release("v1.2.0", draft=True)
        self.publish()
        record = self.published()
        self.assertEqual((record["id"], record["draft"], record["prerelease"]), (draft["id"], False, False))
        self.assertNotIn("create v1.2.0", self.github.changes)

    def test_prerelease_draft_is_refused_and_left_unchanged(self) -> None:
        self.github.add_release("v1.2.0", draft=True, prerelease=True, assets={"alpha-skill.zip": b"alpha"})
        self.assert_refused("is marked as a pre-release")
        self.assertEqual(self.github.changes, [])
        self.assertEqual((self.published()["draft"], self.published()["prerelease"]), (True, True))

    def test_published_prerelease_is_refused_and_left_unchanged(self) -> None:
        self.github.add_release("v1.2.0", draft=False, prerelease=True, assets=self.contents)
        self.assert_refused("is marked as a pre-release")
        self.assertEqual(self.github.changes, [])

    def test_prerelease_state_returned_after_publication_is_reported(self) -> None:
        github = self.github

        def publish_as_prerelease(release_id: int, make_latest: bool) -> dict:
            github.changes.append(f"publish {release_id} latest={make_latest}")
            record = next(r for r in github.releases if r["id"] == release_id)
            record.update(draft=False, prerelease=True)
            return dict(record)

        github.publish = publish_as_prerelease
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        self.assertIn("final state is not as expected", str(caught.exception))
        self.assertIn("is marked as a pre-release", str(caught.exception))

    # F03: the release is read again after the uploads; it must still be a stable draft for the tag
    def change_after_uploads(self, change, when: str = "upload") -> None:
        """Apply change(record) to the draft once its last asset is uploaded ("upload"), or just after the
        workflow reads the release back ("refresh"), as another actor on GitHub could."""
        github, original_upload, original_get = self.github, self.github.upload_asset, self.github.get_release
        uploads: list[str] = []

        def upload_asset(tag: str, path: Path) -> None:
            original_upload(tag, path)
            uploads.append(path.name)
            if when == "upload" and len(uploads) == len(self.contents):
                change(next(r for r in github.releases if r["tag_name"] == tag))

        def get_release(release_id: int) -> dict:
            result = original_get(release_id)
            if when == "refresh" and len(uploads) == len(self.contents):
                change(next(r for r in github.releases if r["id"] == release_id))
            return result

        github.upload_asset, github.get_release = upload_asset, get_release

    def assert_conflict_stops_before_publication(self, change, *fragments: str, when: str = "upload") -> None:
        self.change_after_uploads(change, when)
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        message = str(caught.exception)
        for fragment in fragments + ("was not published", "re-run the workflow"):
            self.assertIn(fragment, message)
        # The uploads happened before the conflict; nothing at all changed after it.
        self.assertEqual(self.github.changes, ["create v1.2.0", "upload alpha-skill.zip", "upload beta-skill.zip"])

    def test_valid_draft_through_upload_is_published_once(self) -> None:
        self.change_after_uploads(lambda record: None)
        self.publish()
        self.assertEqual(self.github.changes, ["create v1.2.0", "upload alpha-skill.zip", "upload beta-skill.zip",
                                               "publish 101 latest=True"])
        self.assertEqual((self.published()["draft"], self.published()["prerelease"]), (False, False))

    def test_draft_that_becomes_a_prerelease_during_upload_is_not_published(self) -> None:
        self.assert_conflict_stops_before_publication(lambda r: r.update(prerelease=True), "is marked as a pre-release")

    def test_draft_whose_tag_changes_during_upload_is_not_published(self) -> None:
        self.assert_conflict_stops_before_publication(lambda r: r.update(tag_name="v9.9.9"),
                                                      "is for tag 'v9.9.9', not v1.2.0")

    def test_draft_published_elsewhere_during_upload_is_not_touched(self) -> None:
        self.assert_conflict_stops_before_publication(lambda r: r.update(draft=False), "is not a draft")
        record = self.published()
        self.assertEqual((record["draft"], record["prerelease"], len(record["assets"])), (False, False, 2))
        self.assertIsNone(self.github.latest_tag(), "the workflow must not set Latest on a release it did not publish")

    def test_refreshed_release_with_missing_or_invalid_state_is_not_published(self) -> None:
        cases = [
            (lambda r: r.pop("prerelease"), "is marked as a pre-release (None)"),
            (lambda r: r.update(prerelease="false"), "is marked as a pre-release ('false')"),
            (lambda r: r.pop("draft"), "is not a draft"),
            (lambda r: r.update(draft="true"), "is not a draft"),
            (lambda r: r.pop("tag_name"), "is for tag None, not v1.2.0"),
        ]
        for change, fragment in cases:
            with self.subTest(fragment=fragment):
                self.github = FakeGitHub()
                self.assert_conflict_stops_before_publication(change, fragment)

    def test_change_just_after_the_refresh_is_caught_before_publication(self) -> None:
        # The listing read to decide Latest is newer than the refreshed release; it is checked as well.
        self.assert_conflict_stops_before_publication(lambda r: r.update(prerelease=True), "is marked as a pre-release",
                                                      when="refresh")

    def test_draft_deleted_just_before_publication_is_not_published(self) -> None:
        self.assert_conflict_stops_before_publication(lambda r: self.github.releases.remove(r),
                                                      "release 101 no longer exists", when="refresh")

    def test_published_release_without_a_draft_flag_is_not_accepted_on_a_rerun(self) -> None:
        record = self.github.add_release("v1.2.0", draft=False, assets=self.contents)
        record.pop("draft")
        record["latest"] = True
        self.assert_refused("not reported as published (draft=None)")
        self.assertEqual(self.github.changes, [])

    def test_draft_flag_must_be_true_before_any_upload(self) -> None:
        self.github.add_release("v1.2.0", draft="true")
        self.assert_refused("is not a draft (draft='true')")
        self.assertEqual(self.github.changes, [])

    def test_retry_after_a_conflict_publishes_once_the_draft_is_valid_again(self) -> None:
        self.change_after_uploads(lambda r: r.update(prerelease=True))
        with self.assertRaises(release.ReleaseError):
            self.publish()
        self.github = FakeGitHub()  # the maintainer deleted the draft, as the message asks; the run is repeated
        self.publish()
        self.assertEqual((self.published()["draft"], self.published()["prerelease"]), (False, False))
        self.assertIn("publish 101 latest=True", self.github.changes)

    # F04: Latest state on repeated runs
    def test_rerun_with_identical_release_correctly_latest_succeeds_without_changes(self) -> None:
        self.github.add_release("v1.1.0", draft=False)
        self.github.add_release("v1.2.0", draft=False, assets=self.contents)["latest"] = True
        self.assertIn("expected Latest release; nothing changed", self.publish())
        self.assertEqual(self.github.changes, [])

    def test_rerun_with_latest_missing_is_reported_without_changes(self) -> None:
        self.github.add_release("v1.2.0", draft=False, assets=self.contents)
        self.assert_refused("GitHub marks no release as Latest, but the highest published stable release is v1.2.0")
        self.assertEqual(self.github.changes, [])

    def test_rerun_with_latest_on_an_older_version_is_reported_without_changes(self) -> None:
        self.github.add_release("v1.1.0", draft=False)["latest"] = True
        self.github.add_release("v1.2.0", draft=False, assets=self.contents)
        self.assert_refused("GitHub marks v1.1.0 as Latest, but the highest published stable release is v1.2.0")
        self.assertEqual(self.github.changes, [])

    def test_rerun_of_an_older_release_keeps_the_newer_release_latest(self) -> None:
        self.github.tag_commits["v1.1.9"] = COMMIT
        self.github.add_release("v1.1.9", draft=False, assets=self.contents)
        self.github.add_release("v1.2.0", draft=False)["latest"] = True
        self.assertIn("nothing changed", self.publish("v1.1.9"))
        self.assertEqual((self.github.changes, self.github.latest_tag()), ([], "v1.2.0"))

    def test_rerun_ignores_a_newer_prerelease_when_checking_latest(self) -> None:
        self.github.add_release("v1.2.0", draft=False, assets=self.contents)["latest"] = True
        self.github.add_release("v1.3.0", draft=False, prerelease=True)
        self.assertIn("nothing changed", self.publish())

    def test_version_mismatch_stops_before_any_github_request(self) -> None:
        write_manifests(self.sources, "1.1.0", "1.1.0")
        self.assert_refused("does not match the plugin version '1.1.0'")
        self.assertEqual((self.github.requests, self.github.changes), (0, []))

    def test_empty_archive_folder(self) -> None:
        for path in self.archives.iterdir():
            path.unlink()
        self.assert_refused("no files to publish")

    def test_rules_and_prompts_are_published_with_the_skills(self) -> None:
        documents = {"alpha-skill.md": b"rule", "alpha-skill.prompt.md": b"prompt", "alpha-skill.profile.md": b"profile"}
        for name, data in documents.items():
            (self.archives / name).write_bytes(data)
        self.contents.update(documents)
        self.assertEqual(self.publish(), "published v1.2.0 with 5 files")
        self.assertEqual({a["name"] for a in self.published()["assets"]}, set(self.contents))

    def test_files_that_are_not_release_files_stop_before_any_change(self) -> None:
        for name in (".package-skills.json", "notes.txt", "README.md", "a.other.md", "Alpha.zip"):
            with self.subTest(name=name):
                (self.archives / name).write_bytes(b"x")
                self.assert_refused(f"unexpected entries {name}")
                self.assertEqual(self.github.changes, [])
                (self.archives / name).unlink()
        (self.archives / "folder.zip").mkdir()
        self.assert_refused("unexpected entries folder.zip")


class PolicyTest(unittest.TestCase):
    def test_release_tags(self) -> None:
        self.assertEqual(release.parse_release_tag("v0.1.0"), (0, 1, 0))
        self.assertEqual(release.parse_release_tag("v10.20.30"), (10, 20, 30))
        for invalid in ("1.2.3", "v1.2", "v1.2.3.4", "v01.2.3", "v1.02.3", "v1.2.3-rc.1", "v1.2.3+build",
                        "V1.2.3", "v1.2.3 ", "v1.2.3\n", "v1.2.3;id", ""):
            with self.subTest(tag=invalid), self.assertRaises(release.ReleaseError):
                release.parse_release_tag(invalid)

    def test_latest_uses_semantic_version_order(self) -> None:
        releases = [{"tag_name": "v1.10.0"}, {"tag_name": "v2.0.0", "draft": True},
                    {"tag_name": "v3.0.0", "prerelease": True}, {"tag_name": "nightly"}]
        self.assertTrue(release.should_mark_latest("v1.10.1", releases))
        self.assertFalse(release.should_mark_latest("v1.9.0", releases))
        self.assertTrue(release.should_mark_latest("v0.1.0", []))

    def test_expected_latest_is_the_highest_published_stable_version(self) -> None:
        releases = [{"tag_name": "v1.10.0"}, {"tag_name": "v1.9.0"}, {"tag_name": "v2.0.0", "draft": True},
                    {"tag_name": "v3.0.0", "prerelease": True}, {"tag_name": "nightly"}]
        self.assertEqual(release.expected_latest_tag(releases), "v1.10.0")
        self.assertIsNone(release.expected_latest_tag([{"tag_name": "v1.0.0", "draft": True}]))

    def test_release_state_problems(self) -> None:
        stable = {"id": 1, "tag_name": "v1.2.0", "draft": False, "prerelease": False}
        self.assertEqual(release.release_state_problems(stable, "v1.2.0", published=True), [])
        self.assertEqual(release.release_state_problems(dict(stable, draft=True), "v1.2.0", published=False), [])
        for changed, fragment in (({"prerelease": True}, "pre-release"), ({"prerelease": None}, "pre-release"),
                                  ({"draft": True}, "still a draft"), ({"tag_name": "v1.2.1"}, "not v1.2.0"),
                                  ({"draft": None}, "not reported as published (draft=None)"),
                                  ({"draft": "false"}, "not reported as published (draft='false')")):
            with self.subTest(changed=changed):
                problems = release.release_state_problems(dict(stable, **changed), "v1.2.0", published=True)
                self.assertTrue(any(fragment in p for p in problems), problems)

    def test_github_digest_mismatch_is_a_problem(self) -> None:
        plan = release.plan_assets({"a.zip": sha(b"a")},
                                   [{"id": 1, "name": "a.zip", "state": "uploaded", "digest": "sha256:" + "0" * 64}],
                                   {1: sha(b"a")})
        self.assertEqual(len(plan.problems), 1)
        self.assertIn("recorded digest", plan.problems[0])


class VersionPolicyTest(unittest.TestCase):
    """release_version_errors against manifests written to a temporary folder."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def errors(self, tag: str = "v1.2.0", portable: object = "1.2.0", claude: object = "1.2.0") -> list[str]:
        write_manifests(self.root, portable, claude)
        return release.release_version_errors(tag, self.root)

    def assert_error(self, fragment: str, **kwargs) -> None:
        errors = self.errors(**kwargs)
        self.assertTrue(any(fragment in error for error in errors), errors)

    def test_matching_versions(self) -> None:
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.errors("v10.0.3", "10.0.3", "10.0.3"), [])

    def test_tag_differs_from_both_manifests(self) -> None:
        self.assert_error("tag v1.3.0 does not match the plugin version '1.2.0'", tag="v1.3.0")

    def test_manifests_differ(self) -> None:
        self.assert_error("plugin versions differ", claude="1.2.1")
        self.assert_error("plugin versions differ", portable="1.2.1")

    def test_missing_version(self) -> None:
        self.assert_error("plugin.json: `version` is missing", portable=None)
        self.assert_error(".claude-plugin/plugin.json: `version` is missing", claude=None)

    def test_invalid_version(self) -> None:
        for bad in ("1.2", "v1.2.0", "", 120, ["1.2.0"]):
            with self.subTest(version=bad):
                self.assert_error("is missing or not MAJOR.MINOR.PATCH", portable=bad)

    def test_pre_release_manifest_version_does_not_match_a_stable_tag(self) -> None:
        self.assert_error("does not match the plugin version", portable="1.2.0-rc.1", claude="1.2.0-rc.1")

    def test_missing_manifest_file(self) -> None:
        write_manifests(self.root)
        (self.root / ".claude-plugin" / "plugin.json").unlink()
        self.assertIn(".claude-plugin/plugin.json: missing", release.release_version_errors("v1.2.0", self.root))

    def test_manifest_that_is_not_json(self) -> None:
        write_manifests(self.root)
        (self.root / "plugin.json").write_text("{", encoding="utf-8")
        errors = release.release_version_errors("v1.2.0", self.root)
        self.assertTrue(any(e.startswith("plugin.json: cannot be read as JSON") for e in errors), errors)

    def test_manifest_that_readers_could_read_differently(self) -> None:
        # The reported defect: the last of two versions matched the tag, so the release check passed.
        cases = {"duplicate key version": b'{"version": "9.9.9", "version": "1.2.0"}',
                 "duplicate key a": b'{"version": "1.2.0", "x": [{"a": 1, "a": 2}]}',
                 "NaN is not a JSON value": b'{"version": "1.2.0", "x": NaN}',
                 "not valid UTF-8": b'{"version": "1.2.0", "x": "\xff"}'}
        with tempfile.TemporaryDirectory() as archives:
            (Path(archives) / "a.zip").write_bytes(b"A")
            for relative in release.MANIFESTS:
                for message, content in cases.items():
                    with self.subTest(file=relative, message=message):
                        write_manifests(self.root)
                        (self.root / relative).write_bytes(content)
                        errors = release.release_version_errors("v1.2.0", self.root)
                        self.assertEqual(len(errors), 1, errors)
                        self.assertIn(f"{relative}: cannot be read as JSON ({message}", errors[0])
                        github = FakeGitHub()
                        with self.assertRaises(release.ReleaseError):
                            release.publish(github, "v1.2.0", COMMIT, Path(archives), log=lambda _: None, root=self.root)
                        self.assertEqual((github.requests, github.changes), (0, []), "GitHub was not contacted")

    def test_invalid_tags(self) -> None:
        for tag in ("1.2.0", "v1.2", "v01.2.0", "v1.2.0-rc.1", "v1.2.0\n", "release-1.2.0"):
            with self.subTest(tag=tag):
                self.assert_error("is not a release tag", tag=tag)

    def test_skill_versions_are_not_part_of_the_policy(self) -> None:
        write_manifests(self.root)
        skill = self.root / "skills" / "some-skill"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text('---\nname: some-skill\nmetadata:\n  version: "7.0.0"\n---\n', encoding="utf-8")
        self.assertEqual(release.release_version_errors("v1.2.0", self.root), [])


class CheckTagCommandTest(unittest.TestCase):
    """The check-tag command as the release workflow runs it, against this repository's manifests."""

    def run_check(self, tag: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "check-tag", tag], capture_output=True, text=True)

    def current_version(self) -> str:
        return json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]

    def test_tag_matching_the_plugin_version_passes(self) -> None:
        result = self.run_check(f"v{self.current_version()}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matches plugin version", result.stdout)

    def test_tag_not_matching_the_plugin_version_fails(self) -> None:
        major, minor, patch = (int(part) for part in self.current_version().split("."))
        result = self.run_check(f"v{major}.{minor}.{patch + 1}")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("does not match the plugin version", result.stdout)
        self.assertIn("::error::", result.stdout)

    def test_invalid_tag_fails(self) -> None:
        result = self.run_check("v1.2.3-beta")
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a release tag", result.stdout)


class WorkflowTriggerTest(unittest.TestCase):
    """Ordinary pushes and pull requests run validation only; the version policy runs only on tags."""

    def test_validation_workflow_does_not_apply_the_release_policy(self) -> None:
        text = (ROOT / ".github" / "workflows" / "validate-skills.yml").read_text(encoding="utf-8")
        self.assertNotIn("publish_release.py", text)
        self.assertNotIn("check-tag", text)

    def test_release_workflow_runs_only_for_version_tags(self) -> None:
        text = (ROOT / ".github" / "workflows" / "release-skills.yml").read_text(encoding="utf-8")
        trigger = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line.strip() for line in trigger.strip().splitlines()],
                         ["push:", "tags:", '- "v[0-9]+.[0-9]+.[0-9]+"'])
        package = text.split("\n  package:\n", 1)[1].split("\n  publish:\n", 1)[0]
        publish = text.split("\n  publish:\n", 1)[1]
        self.assertLess(package.index("check-tag"), package.index("package_skills.py build"))
        self.assertIn("needs: package", publish)


if __name__ == "__main__":
    unittest.main()
