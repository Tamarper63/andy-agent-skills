#!/usr/bin/env python3
"""Validate a release tag, and publish the verified release files as a GitHub Release.

Run by .github/workflows/release-skills.yml. Not meant to be run by hand: `publish` changes the
GitHub repository.

Usage:
    python scripts/publish_release.py check-tag TAG
    python scripts/publish_release.py publish --repo OWNER/REPO --tag TAG --sha COMMIT --assets DIR

check-tag
    Release version policy. Fails unless all of these hold:
    - TAG is a stable SemVer tag written vMAJOR.MINOR.PATCH, without leading zeros;
    - plugin.json and .claude-plugin/plugin.json are strict JSON (scripts/strict_json.py), so no reader
      sees another version, and each have a valid `version`
      (the MAJOR.MINOR.PATCH rule of scripts/check_distribution.py);
    - the two versions are equal, and equal to TAG without its leading v.
    Skill versions (metadata.version in each SKILL.md) are independent and not checked.

publish
    0. Applies the check-tag policy again, before any request to GitHub.
    1. Confirms that TAG exists and points to COMMIT, the commit that was validated and packaged.
    2. Finds the release for TAG. More than one release for the tag stops the run.
       - None: creates a draft with generated release notes.
       - A draft: reuses it, keeping its title and notes.
       - Published: never modified. The run succeeds only if its assets match the files in DIR.
    3. Compares the draft's assets with the files in DIR, the output of scripts/package_skills.py,
       downloading each one and comparing SHA-256. Missing files are uploaded. A differing, unexpected, duplicate or incomplete asset stops the
       run and leaves the draft unpublished: nothing is deleted or overwritten.
    4. Confirms the tag again, then publishes the draft. It is marked Latest only when its version is
       higher than every published stable release, so a delayed run for an older version cannot take
       Latest from a newer one.
    5. Reads the release back and confirms its tag, that it is neither a draft nor a pre-release, its
       assets, and that GitHub marks the highest published stable version as Latest.
    A draft or published release marked as a pre-release is refused and left unchanged. A repeated run
    for a published release succeeds only when the same checks as step 5 pass.

GitHub access goes through the GitHub CLI (`gh api`, `gh release upload`) with GH_TOKEN.
Exit status: 0 on success, 1 on failure, 2 for invalid arguments.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_skills import is_asset_name  # noqa: E402  (same folder; not a package)
from strict_json import read_json  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFESTS = ("plugin.json", ".claude-plugin/plugin.json")
RELEASE_TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
COMMIT = re.compile(r"[0-9a-f]{40}")


class ReleaseError(Exception):
    """A condition that must stop the release; the message explains what to do."""


def parse_release_tag(tag: str) -> tuple[int, int, int]:
    match = RELEASE_TAG.fullmatch(tag)
    if not match:
        raise ReleaseError(f"{tag!r} is not a release tag: use vMAJOR.MINOR.PATCH, such as v1.2.0, "
                           "without leading zeros or pre-release suffixes")
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def _distribution_rules():
    """scripts/check_distribution.py, loaded by path so its version rule has one definition."""
    spec = importlib.util.spec_from_file_location("check_distribution", Path(__file__).with_name("check_distribution.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MANIFEST_VERSION = _distribution_rules().SEMVER


def release_version_errors(tag: str, root: Path = REPO_ROOT) -> list[str]:
    """Return every violation of the release version policy for tag; an empty list means it holds."""
    errors: list[str] = []
    try:
        tag_version: str | None = ".".join(str(part) for part in parse_release_tag(tag))
    except ReleaseError as exc:
        errors.append(str(exc))
        tag_version = None
    versions: dict[str, str] = {}
    for relative in MANIFESTS:
        try:
            data = read_json(root / relative)
        except FileNotFoundError:
            errors.append(f"{relative}: missing")
            continue
        except (OSError, ValueError) as exc:
            errors.append(f"{relative}: cannot be read as JSON ({exc})")
            continue
        version = data.get("version") if isinstance(data, dict) else None
        if not isinstance(version, str) or not MANIFEST_VERSION.match(version):
            errors.append(f"{relative}: `version` is missing or not MAJOR.MINOR.PATCH (found {version!r})")
            continue
        versions[relative] = version
    if len(set(versions.values())) > 1:
        errors.append("plugin versions differ: " + ", ".join(f"{path} {v!r}" for path, v in versions.items()))
    elif tag_version is not None and len(versions) == len(MANIFESTS) and tag_version not in versions.values():
        errors.append(f"tag {tag} does not match the plugin version {next(iter(versions.values()))!r}: "
                      f"set `version` to {tag_version!r} in {' and '.join(MANIFESTS)} and tag that commit, "
                      "or tag the commit v<plugin version>")
    return errors


def require_release_versions(tag: str, root: Path = REPO_ROOT) -> str:
    errors = release_version_errors(tag, root)
    if errors:
        raise ReleaseError("release version policy failed; nothing was created or uploaded:\n  "
                           + "\n  ".join(errors))
    return ".".join(str(part) for part in parse_release_tag(tag))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- Release policy: pure functions over release data from the GitHub REST API -------------------

def find_release(releases: list[dict], tag: str) -> dict | None:
    matches = [release for release in releases if release.get("tag_name") == tag]
    if len(matches) > 1:
        ids = ", ".join(str(release.get("id")) for release in matches)
        raise ReleaseError(f"{len(matches)} releases use tag {tag} (ids {ids}). Delete the extra drafts "
                           "in the GitHub web interface, keeping the one to publish, then re-run the workflow.")
    return matches[0] if matches else None


def should_mark_latest(tag: str, releases: list[dict]) -> bool:
    """True when tag is newer than every other published, non-prerelease release with a release tag."""
    version = parse_release_tag(tag)
    for release in releases:
        if release.get("draft") or release.get("prerelease") or release.get("tag_name") == tag:
            continue
        try:
            if parse_release_tag(str(release.get("tag_name"))) > version:
                return False
        except ReleaseError:
            continue  # tags outside the release convention do not take part in the comparison
    return True


def expected_latest_tag(releases: list[dict]) -> str | None:
    """The release-convention tag GitHub should mark Latest: the highest published stable version."""
    candidates: list[tuple[tuple[int, int, int], str]] = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        try:
            candidates.append((parse_release_tag(str(release.get("tag_name"))), release["tag_name"]))
        except ReleaseError:
            continue
    return max(candidates)[1] if candidates else None


def release_state_problems(release: dict, tag: str, published: bool) -> list[str]:
    """Differences between a release and the state a stable release for tag must have."""
    problems = []
    if release.get("tag_name") != tag:
        problems.append(f"release {release.get('id')} is for tag {release.get('tag_name')!r}, not {tag}")
    if release.get("prerelease") is not False:
        problems.append(f"release {release.get('id')} is marked as a pre-release ({release.get('prerelease')!r}); "
                        "this workflow publishes stable releases only")
    draft = release.get("draft")
    if published and draft is not False:
        state = "still a draft" if draft is True else f"not reported as published (draft={draft!r})"
        problems.append(f"release {release.get('id')} is {state}")
    if not published and draft is not True:
        problems.append(f"release {release.get('id')} is not a draft (draft={draft!r})")
    return problems


def require_unchanged_draft(release: dict | None, release_id: int, tag: str) -> None:
    """Stop before publication if the draft read back from GitHub is no longer the stable draft for tag.

    Another actor can change a draft while its assets upload. GitHub has no conditional update, so a change
    after the last read is still possible; the check after publication reports that case."""
    if release is None:
        problems = [f"release {release_id} no longer exists"]
    else:
        problems = release_state_problems(release, tag, published=False)
        if release.get("id") != release_id:
            problems.append(f"GitHub returned release {release.get('id')!r} instead of {release_id}")
    if problems:
        raise ReleaseError(
            f"draft {release_id} for {tag} changed on GitHub while this run was working on it, so it was not "
            "published. The assets uploaded so far remain on it:\n  " + "\n  ".join(problems)
            + "\nOpen the release in the GitHub web interface. If someone published it, re-run the workflow to "
              "verify it; otherwise delete the draft, then re-run the workflow.")


def latest_problems(github: "GitHub") -> list[str]:
    """Compare the release GitHub marks Latest with the highest published stable version."""
    expected = expected_latest_tag(github.list_releases())
    actual = github.latest_tag()
    if actual == expected:
        return []
    return [f"GitHub marks {actual or 'no release'} as Latest, but the highest published stable release is "
            f"{expected or 'none'}. Set the Latest release in the GitHub web interface (allowed for immutable "
            "releases), then re-run the workflow."]


@dataclass
class AssetPlan:
    upload: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def plan_assets(expected: dict[str, str], assets: list[dict], downloaded: dict[int, str]) -> AssetPlan:
    """Compare release assets with the expected files.

    expected maps file name to SHA-256; downloaded maps asset id to the SHA-256 of its downloaded
    content. Files without an asset are uploaded; everything else that differs is a problem.
    """
    plan = AssetPlan()
    by_name: dict[str, list[dict]] = {}
    for asset in assets:
        by_name.setdefault(str(asset.get("name")), []).append(asset)
    for name in sorted(by_name):
        found = by_name[name]
        if len(found) > 1:
            plan.problems.append(f"{name}: {len(found)} assets share this name")
            continue
        asset = found[0]
        if name not in expected:
            plan.problems.append(f"{name}: unexpected asset; this release holds only the files built for its tag")
            continue
        if asset.get("state") != "uploaded":
            plan.problems.append(f"{name}: asset state is {asset.get('state')!r}, not 'uploaded' (incomplete upload)")
            continue
        content = downloaded.get(asset.get("id"))
        if content != expected[name]:
            plan.problems.append(f"{name}: asset content differs from the file built for this tag")
            continue
        digest = asset.get("digest")
        if isinstance(digest, str) and digest.startswith("sha256:") and digest != f"sha256:{expected[name]}":
            plan.problems.append(f"{name}: GitHub's recorded digest {digest} differs from the file built for this tag")
    plan.upload = sorted(set(expected) - set(by_name))
    return plan


# --- GitHub access -------------------------------------------------------------------------------

class GitHub(Protocol):
    def list_releases(self) -> list[dict]: ...
    def tag_commit(self, tag: str) -> str | None: ...
    def create_draft(self, tag: str, commit: str) -> dict: ...
    def get_release(self, release_id: int) -> dict: ...
    def download_asset(self, asset_id: int, destination: Path) -> None: ...
    def upload_asset(self, tag: str, path: Path) -> None: ...
    def publish(self, release_id: int, make_latest: bool) -> dict: ...
    def latest_tag(self) -> str | None: ...


class GhCli:
    """GitHub REST API access through the GitHub CLI, authenticated with GH_TOKEN."""

    def __init__(self, repo: str):
        self.repo = repo

    def _run(self, arguments: list[str], stdout=subprocess.PIPE) -> subprocess.CompletedProcess:
        result = subprocess.run(["gh", *arguments], stdout=stdout, stderr=subprocess.PIPE)
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", "replace").strip()
            raise ReleaseError(f"gh {' '.join(arguments[:3])} failed: {message}")
        return result

    def _api(self, *arguments: str) -> object:
        output = self._run(["api", "-H", "Accept: application/vnd.github+json", *arguments]).stdout
        return json.loads(output) if output.strip() else None

    def list_releases(self) -> list[dict]:
        pages = self._api("--paginate", "--slurp", f"repos/{self.repo}/releases?per_page=100")
        return [release for page in pages for release in page]

    def tag_commit(self, tag: str) -> str | None:
        try:
            reference = self._api(f"repos/{self.repo}/git/ref/tags/{tag}")
        except ReleaseError as exc:
            if "404" in str(exc) or "Not Found" in str(exc):
                return None
            raise
        target = reference["object"]
        for _ in range(5):  # an annotated tag points to a tag object, which points to the commit
            if target["type"] != "tag":
                break
            target = self._api(f"repos/{self.repo}/git/tags/{target['sha']}")["object"]
        return target["sha"] if target["type"] == "commit" else None

    def create_draft(self, tag: str, commit: str) -> dict:
        # target_commitish applies only if the tag no longer exists, so even then the release cannot
        # point anywhere but the validated commit.
        return self._api("-X", "POST", f"repos/{self.repo}/releases", "-f", f"tag_name={tag}",
                         "-f", f"name={tag}", "-f", f"target_commitish={commit}", "-F", "draft=true",
                         "-F", "prerelease=false", "-F", "generate_release_notes=true")

    def get_release(self, release_id: int) -> dict:
        return self._api(f"repos/{self.repo}/releases/{release_id}")

    def download_asset(self, asset_id: int, destination: Path) -> None:
        with destination.open("wb") as stream:
            self._run(["api", "-H", "Accept: application/octet-stream",
                       f"repos/{self.repo}/releases/assets/{asset_id}"], stdout=stream)

    def upload_asset(self, tag: str, path: Path) -> None:
        # No --clobber: an asset of the same name is never replaced.
        self._run(["release", "upload", tag, str(path), "--repo", self.repo])

    def publish(self, release_id: int, make_latest: bool) -> dict:
        return self._api("-X", "PATCH", f"repos/{self.repo}/releases/{release_id}", "-F", "draft=false",
                         "-f", f"make_latest={'true' if make_latest else 'false'}")

    def latest_tag(self) -> str | None:
        try:
            return self._api(f"repos/{self.repo}/releases/latest")["tag_name"]
        except ReleaseError as exc:
            if "404" in str(exc) or "Not Found" in str(exc):
                return None
            raise


# --- Workflow --------------------------------------------------------------------------------------

def expected_assets(assets_dir: Path) -> dict[str, Path]:
    """The files to publish. Which items they must cover is checked by `package_skills.py verify`, run before."""
    assets, others = {}, []
    for entry in sorted(assets_dir.iterdir()):
        if is_asset_name(entry.name) and entry.is_file() and not entry.is_symlink():
            assets[entry.name] = entry
        else:
            others.append(entry.name)
    if others:
        raise ReleaseError(f"{assets_dir}: unexpected entries {', '.join(others)}")
    if not assets:
        raise ReleaseError(f"{assets_dir}: no files to publish")
    return assets


def require_tag_at(github: GitHub, tag: str, commit: str) -> None:
    actual = github.tag_commit(tag)
    if actual is None:
        raise ReleaseError(f"tag {tag} does not exist in the repository; nothing was published")
    if actual != commit:
        raise ReleaseError(f"tag {tag} now points to {actual}, not the validated commit {commit}. "
                           "The tag was moved after this run started; nothing was published.")


def compare_assets(github: GitHub, release: dict, assets: dict[str, Path], work: Path) -> AssetPlan:
    expected = {name: sha256_file(path) for name, path in assets.items()}
    downloaded: dict[int, str] = {}
    for asset in release.get("assets", []):
        if asset.get("state") == "uploaded" and asset.get("name") in expected:
            target = work / f"asset-{asset['id']}"
            github.download_asset(asset["id"], target)
            downloaded[asset["id"]] = sha256_file(target)
    return plan_assets(expected, release.get("assets", []), downloaded)


def publish(github: GitHub, tag: str, commit: str, assets_dir: Path, log=print, root: Path = REPO_ROOT) -> str:
    """Run the release steps; return a one-line outcome or raise ReleaseError."""
    require_release_versions(tag, root)
    assets = expected_assets(assets_dir)
    require_tag_at(github, tag, commit)
    release = find_release(github.list_releases(), tag)

    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        if release is not None and not release.get("draft"):
            # A repeated run: report success only if the published release is exactly what this run
            # would have produced, including the Latest marker. A published release is never modified.
            plan = compare_assets(github, release, assets, work)
            details = (release_state_problems(release, tag, published=True) + plan.problems
                       + [f"{name}: missing from the published release" for name in plan.upload])
            if not details:
                details = latest_problems(github)
            if details:
                raise ReleaseError(f"release {tag} is already published but is not in the expected state; it "
                                   "was not modified:\n  " + "\n  ".join(details))
            return f"release {tag} was already published with identical assets and the expected Latest release; nothing changed"

        if release is None:
            release = github.create_draft(tag, commit)
            log(f"created draft release {release['id']} for {tag}")
        else:
            log(f"reusing draft release {release['id']} for {tag}")
        problems = release_state_problems(release, tag, published=False)
        if problems:
            raise ReleaseError(f"draft {release.get('id')} cannot be published by this workflow and was not "
                               "modified:\n  " + "\n  ".join(problems)
                               + "\nDelete the draft in the GitHub web interface, then re-run the workflow.")

        plan = compare_assets(github, release, assets, work)
        if plan.problems:
            raise ReleaseError(f"draft {release['id']} for {tag} was left unpublished:\n  "
                               + "\n  ".join(plan.problems)
                               + "\nDelete the listed assets from the draft, or delete the draft, then re-run "
                                 "the workflow.")
        for name in plan.upload:
            github.upload_asset(tag, assets[name])
            log(f"uploaded {name}")

        release_id = release["id"]
        release = github.get_release(release_id)
        require_unchanged_draft(release, release_id, tag)
        plan = compare_assets(github, release, assets, work)
        if plan.problems or plan.upload:
            details = plan.problems + [f"{name}: not found after upload" for name in plan.upload]
            raise ReleaseError(f"draft {release['id']} for {tag} was left unpublished after upload:\n  "
                               + "\n  ".join(details))

        require_tag_at(github, tag, commit)
        releases = github.list_releases()  # the last read before publication: check the draft in it again
        require_unchanged_draft(next((r for r in releases if r.get("id") == release_id), None), release_id, tag)
        make_latest = should_mark_latest(tag, releases)
        github.publish(release_id, make_latest)
        log(f"published {tag}{' as Latest' if make_latest else ' (a newer release stays Latest)'}")

        published = github.get_release(release_id)
        plan = compare_assets(github, published, assets, work)
        details = (release_state_problems(published, tag, published=True) + plan.problems
                   + [f"{name}: missing after publication" for name in plan.upload])
        if not details:
            details = latest_problems(github)
        if details:
            raise ReleaseError(f"release {tag} was published but its final state is not as expected:\n  "
                               + "\n  ".join(details))
        immutable = published.get("immutable")
        log(f"release immutability reported by GitHub: {immutable if immutable is not None else 'not reported'}")
    return f"published {tag} with {len(assets)} files"


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-tag", help="check a release tag against the plugin versions")
    check.add_argument("tag")
    release = commands.add_parser("publish", help="publish the release files for a tag (changes GitHub)")
    release.add_argument("--repo", required=True)
    release.add_argument("--tag", required=True)
    release.add_argument("--sha", required=True)
    release.add_argument("--assets", required=True, type=Path)
    options = parser.parse_args(arguments)

    try:
        if options.command == "check-tag":
            version = require_release_versions(options.tag)
            print(f"release tag {options.tag} matches plugin version {version} in {' and '.join(MANIFESTS)}")
            return 0
        if not REPOSITORY.fullmatch(options.repo):
            raise ReleaseError(f"{options.repo!r} is not OWNER/REPO")
        if not COMMIT.fullmatch(options.sha):
            raise ReleaseError(f"{options.sha!r} is not a full commit SHA")
        print(publish(GhCli(options.repo), options.tag, options.sha, options.assets))
        return 0
    except ReleaseError as exc:
        print(f"::error::{str(exc).splitlines()[0]}")
        print(f"FAIL {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
