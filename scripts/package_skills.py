#!/usr/bin/env python3
"""Build the files of a release - every skill, rule, prompt template and profile - and verify them.

Usage:
    python scripts/package_skills.py build  --output DIR [--root DIR]
    python scripts/package_skills.py verify --output DIR [--root DIR] [--expected-files FILE]

Release files, one per item of the repository at --root (default: this repository):
    <id>.zip        skills/<id>/: the complete skill folder
    <id>.md         rules/<id>.md: the rule, byte for byte
    <id>.prompt.md  prompt-templates/<id>.md: its prompt, the `text` code block under "## Prompt"
    <id>.profile.md profiles/<id>.json, for a profile that can be installed alone (`installable`): its
                    rules in load order, each between its own markers, separated by one blank line
An id has only a-z, 0-9 and single hyphens, so two items never get the same file name, also when a
profile and a rule share an id.

build
    Every directory skills/<name>/ is a skill and must contain SKILL.md whose frontmatter `name` is
    <name>. Each skill becomes DIR/<name>.zip with one top-level folder, <name>/, holding the skill's
    files at their original relative paths and with their original bytes. Single-file and multi-file
    skills are packaged the same way. Every other file of rules/ and prompt-templates/ than README.md
    must be an item, <id>.md.

    A profile's file holds the bytes that installing its rules one by one, in its load order, into an empty
    CLAUDE.md or AGENTS.md writes: for each rule, its BEGIN marker line, the rule (a final newline added if
    it has none) and its END marker line, with one empty line between rules. The profiles are read and
    checked by scripts/build_profile_assets.py, which owns their format; a profile it reports as invalid
    fails the build. A repository without a profiles/ directory releases no profiles.

    Operating-system metadata, caches, editor backups and VCS folders are left out and, in a skill,
    listed in the output. Any other hidden file, a symbolic link, a special file, an unsafe file name, or two names
    that differ only in case fails the build: such content is not packaged silently either way.

    Release files are reproducible for identical inputs with the same Python and zlib: archive entries are sorted,
    timestamps are fixed, and permissions are normalized to 0644, or 0755 for files with an execute bit.

    skills/, rules/ and prompt-templates/ must not be symbolic links, and nothing inside them may be
    one, so only files under those directories can be packaged.

    All files are built in a staging folder and verified before DIR is replaced, so DIR never holds
    a partial build or a file left over from an earlier run. DIR also receives .package-skills.json,
    which records each file this script wrote and its SHA-256. An existing DIR is replaced only when
    it is empty, or when every entry in it is recorded there and unchanged; otherwise the build stops
    and names the entries it will not delete. If replacing DIR fails, the previous DIR is restored.
    Nothing in the source folders is modified.

verify
    Checks that DIR holds exactly one file per item and nothing else; that each archive passes
    its CRC checks, has the expected layout, and matches the skill's files byte for byte, including the
    execute bit; and that each rule, prompt and profile equals what its source gives. A .package-skills.json
    in DIR, if present, must record exactly these files.
    With --expected-files, the items, and the file set of each archive, must also equal the list in FILE:
    NUL-separated paths relative to --root, as printed by
    `git ls-files -z -- skills rules prompt-templates profiles` at the repository root, and every listed
    profiles/<id>.json whose `installable` is true must have a release file. This compares the release files
    with an inventory produced independently of this script's own file selection.

Exit status: 0 on success, 1 when packaging or verification fails, 2 for invalid arguments.
This script uses only the Python standard library and this folder's scripts, and does not call Git or any
network service.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_profile_assets import Catalog  # noqa: E402  (same folder; not a package)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS, RULES, PROMPTS, PROFILES = "skills", "rules", "prompt-templates", "profiles"
SOURCE_FOLDERS = (SKILLS, RULES, PROMPTS, PROFILES)

# Agent Skills specification: 1-64 characters, lowercase letters, digits and single hyphens, and the
# name must match the parent directory. Rules, prompt templates and profiles use the same form. The names of the
# release files and their download URLs are built from it.
ITEM_ID = re.compile(r"(?=.{1,64}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")
ASSET_SUFFIXES = {SKILLS: ".zip", RULES: ".md", PROMPTS: ".prompt.md", PROFILES: ".profile.md"}

# The comments that delimit an installed rule or profile in CLAUDE.md or AGENTS.md. A profile's release file
# holds each of its rules between that rule's markers. scripts/build_rule_install_commands.py writes the same
# text, so a rule or profile is recognized wherever it was installed from.
MARKER_KINDS = {RULES: "instruction", PROFILES: "profile"}

# Content that is never part of a skill: left out and reported.
EXCLUDED_NAMES = frozenset({
    ".DS_Store", "Thumbs.db", "desktop.ini",                     # operating-system metadata
    ".git", ".hg", ".svn",                                       # version control
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv",  # caches, environments
    ".idea", ".vscode",                                          # editor settings
})
EXCLUDED_SUFFIXES = (".pyc", ".pyo", ".swp", ".swo", ".tmp", ".bak", ".orig", "~")
EXCLUDED_PREFIXES = ("._", ".#")                                # AppleDouble files, editor locks

FIXED_TIMESTAMP = (1980, 1, 1, 0, 0, 0)                         # earliest time a ZIP entry can hold
UNIX_SYSTEM = 3                                                 # ZIP "version made by": Unix
FILE_MODE = 0o644
EXECUTABLE_MODE = 0o755
DIRECTORY_MODE = 0o755
COMPRESSION_LEVEL = 9

# Written into the output folder: the files this script produced there, with their SHA-256. It is
# how a later build knows which entries it may replace; nothing else in the folder is ever removed.
OUTPUT_MANIFEST = ".package-skills.json"
OUTPUT_GENERATOR = "andy-agent-skills scripts/package_skills.py"


def asset_name(folder: str, item_id: str) -> str:
    """The release file of the item item_id of a source folder: the one place that names release files."""
    return f"{item_id}{ASSET_SUFFIXES[folder]}"


def markers(folder: str, item_id: str) -> tuple[str, str]:
    """The BEGIN and END marker lines of a rule or profile, without line ends."""
    kind = MARKER_KINDS[folder]
    return f"<!-- BEGIN library {kind}: {item_id} -->", f"<!-- END library {kind}: {item_id} -->"


def is_asset_name(name: str) -> bool:
    item_id, dot, suffix = name.partition(".")
    return bool(ITEM_ID.fullmatch(item_id)) and dot + suffix in ASSET_SUFFIXES.values()


class PackagingError(Exception):
    """Raised when the release files cannot be built or do not verify."""

    def __init__(self, messages: list[str]):
        super().__init__("\n".join(messages))
        self.messages = messages


@dataclass
class Skill:
    name: str
    directory: Path
    files: list[PurePosixPath] = field(default_factory=list)       # relative to the skill directory
    excluded: list[PurePosixPath] = field(default_factory=list)

    @property
    def asset(self) -> str:
        return asset_name(SKILLS, self.name)


@dataclass(frozen=True)
class Document:
    """A rule, a prompt template or a profile, released as one text file."""
    folder: str
    name: str
    content: bytes                                                  # of the release file

    @property
    def asset(self) -> str:
        return asset_name(self.folder, self.name)

    @property
    def source(self) -> str:
        if self.folder == PROFILES:
            return f"the rules of {PROFILES}/{self.name}.json"
        return f"{self.folder}/{self.name}.md"


@dataclass(frozen=True)
class Items:
    skills: list[Skill]
    documents: list[Document]

    @property
    def assets(self) -> list[str]:
        return [item.asset for item in (*self.skills, *self.documents)]


def is_excluded(name: str) -> bool:
    return name in EXCLUDED_NAMES or name.endswith(EXCLUDED_SUFFIXES) or name.startswith(EXCLUDED_PREFIXES) \
        or (name.startswith("#") and name.endswith("#"))


def unsafe_name_reason(name: str) -> str | None:
    if "\\" in name:
        return "contains a backslash, which some ZIP tools treat as a path separator"
    if any(ord(character) < 32 or ord(character) == 127 for character in name):
        return "contains a control character"
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return "is not valid UTF-8"
    return None


def frontmatter_name(skill_md: Path) -> str:
    """Return the `name` value from SKILL.md's YAML frontmatter.

    Reads the top-level `name:` key as a plain or quoted scalar. Full specification checks are run by
    scripts/validate_skills.py; packaging needs only the name to match the folder and the archive.
    """
    try:
        lines = skill_md.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        raise ValueError("SKILL.md is not valid UTF-8") from None
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md does not start with YAML frontmatter (---)")
    try:
        end = next(index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---")
    except StopIteration:
        raise ValueError("SKILL.md frontmatter is not closed with ---") from None
    for line in lines[1:end]:
        match = re.match(r"^name:(.*)$", line)
        if not match:
            continue
        value = match.group(1).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            return value[1:-1]
        return re.sub(r"\s+#.*$", "", value)
    raise ValueError("SKILL.md frontmatter has no top-level `name`")


def collect_files(skill: Skill, errors: list[str]) -> None:
    """Fill skill.files and skill.excluded by walking the skill directory without following links."""
    seen_case_folded: dict[str, PurePosixPath] = {}

    def walk(directory: Path, relative: PurePosixPath) -> None:
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                path = relative / entry.name
                label = f"skills/{skill.name}/{path.as_posix()}"
                if is_excluded(entry.name):
                    skill.excluded.append(path)
                    continue
                reason = unsafe_name_reason(entry.name)
                if reason:
                    errors.append(f"{label}: file name {reason}")
                    continue
                if entry.is_symlink():
                    errors.append(f"{label}: symbolic links are not packaged; replace it with the file itself")
                    continue
                if entry.name.startswith("."):
                    errors.append(f"{label}: hidden file or folder in a skill; remove it or add it to the exclusions")
                    continue
                folded = path.as_posix().casefold()
                if folded in seen_case_folded:
                    errors.append(f"{label}: conflicts with {seen_case_folded[folded].as_posix()} "
                                  "on case-insensitive file systems")
                    continue
                seen_case_folded[folded] = path
                if entry.is_dir(follow_symlinks=False):
                    walk(Path(entry.path), path)
                elif entry.is_file(follow_symlinks=False):
                    skill.files.append(path)
                else:
                    errors.append(f"{label}: not a regular file or folder")

    walk(skill.directory, PurePosixPath())


def source_folder_errors(directory: Path) -> list[str]:
    if directory.is_symlink():
        return [f"{directory}: the {directory.name} directory is a symbolic link; use the real directory, "
                "so that only files under it can be packaged"]
    if not directory.is_dir():
        return [f"{directory}: {directory.name} directory not found"]
    return []


def discover_skills(skills_dir: Path) -> tuple[list[Skill], list[str]]:
    """Return every skill under skills_dir with its files, and the errors that prevent packaging."""
    errors = source_folder_errors(skills_dir)
    skills: list[Skill] = []
    if errors:
        return skills, errors
    for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name):
        if is_excluded(entry.name) or (entry.is_file() and not entry.is_symlink()):
            continue  # skills/README.md and other top-level files are documentation, not skills
        label = f"skills/{entry.name}"
        if entry.is_symlink():
            errors.append(f"{label}: symbolic links are not packaged")
            continue
        if not entry.is_dir():
            errors.append(f"{label}: not a regular file or folder")
            continue
        skill_md = entry / "SKILL.md"
        if skill_md.is_symlink() or not skill_md.is_file():
            errors.append(f"{label}: missing SKILL.md (every folder in skills/ is packaged as a skill)")
            continue
        try:
            declared = frontmatter_name(skill_md)
        except ValueError as exc:
            errors.append(f"{label}/SKILL.md: {exc}")
            continue
        if not ITEM_ID.fullmatch(entry.name):
            errors.append(f"{label}: folder name is not a valid skill name "
                          "(1-64 lowercase letters, digits and single hyphens)")
            continue
        if declared != entry.name:
            errors.append(f"{label}/SKILL.md: name {declared!r} does not match the folder name {entry.name!r}")
            continue
        skill = Skill(entry.name, entry)
        collect_files(skill, errors)
        skills.append(skill)
    if not skills and not errors:
        errors.append(f"{skills_dir}: no skills found")
    return skills, errors


def prompt_text(markdown: str) -> str:
    """The prompt of a prompt template: the content of the one `text` code block that is its "## Prompt" section.

    The block's own lines may look like headings, so the block is found first and the section is
    taken to end at the first heading after it. prompt-templates/README.md describes the layout.
    """
    def blank(line: str) -> bool:
        return not line.strip(" \t\r\v\f\0")

    lines = markdown.split("\n")
    headings = [number for number, line in enumerate(lines) if line == "## Prompt"]
    if len(headings) != 1:
        raise ValueError(f'needs exactly one "## Prompt" section, found {len(headings)}')
    body = lines[headings[0] + 1:]
    first = next((number for number, line in enumerate(body) if not blank(line)), None)
    opening = None if first is None else re.fullmatch(r"(`{3,})text[ \t]*", body[first])
    if not opening:
        raise ValueError('its "## Prompt" section must start with a ```text code block')
    closing = re.compile(rf"`{{{len(opening.group(1))},}}[ \t]*")
    close = next((number for number in range(first + 1, len(body)) if closing.fullmatch(body[number])), None)
    if close is None:
        raise ValueError("its prompt code block is not closed")
    for line in body[close + 1:]:
        if line.startswith("#"):
            break
        if not blank(line):
            raise ValueError('its "## Prompt" section has text after the prompt code block')
    prompt = body[first + 1:close]
    if all(blank(line) for line in prompt):
        raise ValueError("its prompt code block is empty")
    return "\n".join(prompt) + "\n"


def rule_text(markdown: str) -> str:
    if not markdown.strip():
        raise ValueError("is empty")
    return markdown


def discover_documents(directory: Path, content: Callable[[str], str]) -> tuple[list[Document], list[str]]:
    """Return every rule or prompt template in directory, and the errors that prevent releasing them."""
    errors = source_folder_errors(directory)
    documents: list[Document] = []
    if errors:
        return documents, errors
    for entry in sorted(directory.iterdir(), key=lambda p: p.name):
        if is_excluded(entry.name) or entry.name == "README.md":
            continue
        label = f"{directory.name}/{entry.name}"
        if entry.is_symlink():
            errors.append(f"{label}: symbolic links are not packaged")
        elif not entry.is_file() or entry.suffix != ".md" or not ITEM_ID.fullmatch(entry.stem):
            errors.append(f"{label}: not <id>.md (id: 1-64 lowercase letters, digits and single hyphens)")
        else:
            try:
                text = content(entry.read_bytes().decode("utf-8"))
            except UnicodeDecodeError:
                errors.append(f"{label}: not valid UTF-8")
            except ValueError as exc:
                errors.append(f"{label}: {exc}")
            else:
                documents.append(Document(directory.name, entry.stem, text.encode("utf-8")))
    if not documents and not errors:
        errors.append(f"{directory}: no items found")
    return documents, errors


def profile_block(rule_id: str, text: str) -> str:
    """A rule as installed into CLAUDE.md or AGENTS.md: between its markers, ending with a newline."""
    begin, end = markers(RULES, rule_id)
    if not text.endswith("\n"):
        text += "\n"
    return f"{begin}\n{text}{end}\n"


def discover_profiles(root: Path) -> tuple[list[Document], list[str]]:
    """Every profile that can be installed alone, and the errors that prevent releasing them."""
    directory = root / PROFILES
    if not directory.exists() and not directory.is_symlink():
        return [], []
    errors = source_folder_errors(directory)
    if errors:
        return [], errors
    catalog = Catalog(root)
    errors = [f"{PROFILES}: {message}" for message in catalog.validate()]
    if errors:
        return [], errors
    documents: list[Document] = []
    for pid, profile in sorted(catalog.profiles.items()):
        if not profile["installable"]:
            continue
        blocks = []
        for rule_id in catalog.resolve(pid):
            path = root / catalog.components[rule_id]["rule_file"]
            if path.is_symlink() or path.parent != root / RULES:
                errors.append(f"{PROFILES}/{pid}.json: {rule_id} must be a file in {RULES}/, not a symbolic link")
                continue
            try:
                blocks.append(profile_block(rule_id, rule_text(path.read_bytes().decode("utf-8"))))
            except UnicodeDecodeError:
                errors.append(f"{PROFILES}/{pid}.json: {path.relative_to(root).as_posix()} is not valid UTF-8")
            except ValueError as exc:
                errors.append(f"{PROFILES}/{pid}.json: {path.relative_to(root).as_posix()} {exc}")
        documents.append(Document(PROFILES, pid, "\n".join(blocks).encode("utf-8")))
    if not documents and not errors:
        errors.append(f"{directory}: no profile can be installed alone")
    return documents, errors


def discover(root: Path) -> Items:
    """Every item the repository at root releases. Raises PackagingError with every problem found."""
    skills, errors = discover_skills(root / SKILLS)
    documents: list[Document] = []
    for folder, content in ((RULES, rule_text), (PROMPTS, prompt_text)):
        found, problems = discover_documents(root / folder, content)
        documents += found
        errors += problems
    found, problems = discover_profiles(root)
    documents += found
    errors += problems
    if errors:
        raise PackagingError(errors)
    return Items(skills, documents)


def source_mode(path: Path) -> int:
    return EXECUTABLE_MODE if path.stat().st_mode & 0o111 else FILE_MODE


def write_archive(skill: Skill, archive_path: Path) -> None:
    root = PurePosixPath(skill.name)
    directories = {root}
    for relative in skill.files:
        directories.update(root / parent for parent in relative.parents if parent != PurePosixPath("."))
    entries: list[tuple[str, Path | None]] = [(f"{d.as_posix()}/", None) for d in directories]
    entries += [((root / relative).as_posix(), skill.directory / relative) for relative in skill.files]

    root_dir = skill.directory.resolve()
    for _, source in entries:
        if source is not None and (source.is_symlink() or not source.resolve().is_relative_to(root_dir)):
            raise PackagingError([f"skills/{skill.name}: {source} is outside the skill directory or a symbolic link"])
    with zipfile.ZipFile(archive_path, "w") as archive:
        for name, source in sorted(entries, key=lambda item: item[0]):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIMESTAMP)
            info.create_system = UNIX_SYSTEM
            if source is None:
                info.external_attr = ((stat.S_IFDIR | DIRECTORY_MODE) << 16) | 0x10  # 0x10: MS-DOS directory
                archive.writestr(info, b"", compress_type=zipfile.ZIP_STORED)
            else:
                info.external_attr = (stat.S_IFREG | source_mode(source)) << 16
                archive.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED,
                                 compresslevel=COMPRESSION_LEVEL)


def archive_errors(archive_path: Path, skill_name: str, expected: dict[PurePosixPath, Path | None]) -> list[str]:
    """Compare one archive with the expected files.

    expected maps each path relative to the skill folder to its source file, or to None when only the
    path is known (an independent inventory without a source to compare against).
    """
    label = archive_path.name
    try:
        archive = zipfile.ZipFile(archive_path)
    except (OSError, zipfile.BadZipFile) as exc:
        return [f"{label}: not a readable ZIP archive ({exc})"]
    errors: list[str] = []
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            errors.append(f"{label}: duplicate entries: {', '.join(duplicates)}")
        try:
            corrupt = archive.testzip()
        except Exception as exc:  # zipfile raises several exception types for damaged data
            corrupt = f"({exc})"
        if corrupt:
            errors.append(f"{label}: CRC or data check failed for {corrupt}")
        files: dict[PurePosixPath, zipfile.ZipInfo] = {}
        for info in infos:
            path = PurePosixPath(info.filename)
            if info.filename.startswith("/") or "\\" in info.filename or ".." in path.parts or path.parts[:1] != (skill_name,):
                errors.append(f"{label}: entry outside the top-level folder {skill_name}/: {info.filename}")
                continue
            if not info.is_dir():
                if len(path.parts) < 2:
                    errors.append(f"{label}: file entry in place of the top-level folder: {info.filename}")
                    continue
                files[path.relative_to(skill_name)] = info
        missing = sorted(set(expected) - set(files))
        extra = sorted(set(files) - set(expected))
        if missing:
            errors.append(f"{label}: missing files: {', '.join(p.as_posix() for p in missing)}")
        if extra:
            errors.append(f"{label}: unexpected files: {', '.join(p.as_posix() for p in extra)}")
        if errors:
            return errors
        for relative, info in sorted(files.items()):
            source = expected[relative]
            if source is None:
                continue
            if archive.read(info) != source.read_bytes():
                errors.append(f"{label}: {relative.as_posix()} differs from the source file")
            if (info.external_attr >> 16) & 0o777 != source_mode(source):
                errors.append(f"{label}: {relative.as_posix()} has a different file mode from the source")
    return errors


def read_expected_files(list_path: Path) -> dict[str, dict[str, set[PurePosixPath]]]:
    """Group an independent NUL-separated file list by source folder and item.

    A skill's paths are relative to its folder; a rule or prompt template has the one path <id>.md, and a
    profile the one path <id>.json.
    """
    grouped: dict[str, dict[str, set[PurePosixPath]]] = {folder: {} for folder in SOURCE_FOLDERS}
    for raw in list_path.read_bytes().split(b"\0"):
        path = PurePosixPath(raw.decode("utf-8"))
        folder, *rest = path.parts or ("",)
        if folder == SKILLS and len(rest) >= 2:  # skills/<name>/<file>; skills/README.md is not a skill file
            grouped[SKILLS].setdefault(rest[0], set()).add(PurePosixPath(*rest[1:]))
        elif folder in (RULES, PROMPTS) and rest and rest != ["README.md"]:
            relative = PurePosixPath(*rest)
            grouped[folder].setdefault(relative.as_posix().removesuffix(".md"), set()).add(relative)
        elif folder == PROFILES and len(rest) == 1 and rest[0].endswith(".json"):
            grouped[PROFILES].setdefault(rest[0].removesuffix(".json"), set()).add(PurePosixPath(rest[0]))
    return grouped


def verify(root: Path, output_dir: Path, expected_list: Path | None = None) -> Items:
    items = discover(root)
    errors: list[str] = []
    if not output_dir.is_dir():
        raise PackagingError([f"{output_dir}: release folder not found"])
    expected_assets = set(items.assets)
    present = {entry.name for entry in output_dir.iterdir()} - {OUTPUT_MANIFEST}
    regular = {name for name in present if (output_dir / name).is_file() and not (output_dir / name).is_symlink()}
    if (output_dir / OUTPUT_MANIFEST).exists():
        try:
            recorded = read_output_manifest(output_dir)
        except PackagingError as exc:
            errors += exc.messages
        else:
            if set(recorded) != expected_assets:
                errors.append(f"{OUTPUT_MANIFEST}: records {sorted(recorded)}, expected {sorted(expected_assets)}")
            for name in sorted(set(recorded) & regular):
                if sha256_file(output_dir / name) != recorded[name]:
                    errors.append(f"{name}: differs from the SHA-256 recorded in {OUTPUT_MANIFEST}")
    for name in sorted(expected_assets - present):
        errors.append(f"{name}: missing release file")
    for name in sorted(present - expected_assets):
        errors.append(f"{name}: unexpected entry in the release folder")
    for name in sorted((present & expected_assets) - regular):
        errors.append(f"{name}: not a regular file")
    for skill in items.skills:
        if skill.asset in regular:
            expected = {relative: skill.directory / relative for relative in skill.files}
            errors += archive_errors(output_dir / skill.asset, skill.name, expected)
    for document in items.documents:
        if document.asset in regular and (output_dir / document.asset).read_bytes() != document.content:
            errors.append(f"{document.asset}: differs from {document.source}")
    if expected_list is not None:
        errors += independent_errors(root, items, output_dir, regular, expected_list)
    if errors:
        raise PackagingError(errors)
    return items


def installable_profiles(root: Path, listed: dict[str, set[PurePosixPath]]) -> set[str]:
    """The listed profiles, except those whose JSON says `installable: false`; read here without
    build_profile_assets. A file that cannot be read counts as expected, so the comparison reports it."""
    found = set()
    for pid in listed:
        try:
            data = json.loads((root / PROFILES / f"{pid}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found.add(pid)   # unreadable: expected as an item, so the comparison reports it
            continue
        if not isinstance(data, dict) or data.get("installable") is not False:
            found.add(pid)
    return found


def independent_errors(root: Path, items: Items, output_dir: Path, regular: set[str],
                       expected_list: Path) -> list[str]:
    """Compare the items and the contents of the archives with an independent list of source files."""
    listed = read_expected_files(expected_list)
    listed[PROFILES] = dict.fromkeys(installable_profiles(root, listed[PROFILES]), set())
    found = {folder: {d.name for d in items.documents if d.folder == folder} for folder in (RULES, PROMPTS, PROFILES)}
    found[SKILLS] = {skill.name for skill in items.skills}
    errors: list[str] = []
    for folder in SOURCE_FOLDERS:
        errors += [f"{folder}/{name}: listed in {expected_list} but not found as an item"
                   for name in sorted(set(listed[folder]) - found[folder])]
        errors += [f"{folder}/{name}: not listed in {expected_list}"
                   for name in sorted(found[folder] - set(listed[folder]))]
    for skill in items.skills:
        if skill.asset in regular and skill.name in listed[SKILLS]:
            expected = dict.fromkeys(listed[SKILLS][skill.name])
            errors += [f"{message} (compared with {expected_list})"
                       for message in archive_errors(output_dir / skill.asset, skill.name, expected)]
    return errors


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_output_manifest(output_dir: Path) -> dict[str, str]:
    """Return the release files recorded in output_dir's manifest, mapped to their SHA-256."""
    path = output_dir / OUTPUT_MANIFEST
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PackagingError([f"{path}: cannot be read ({exc})"]) from None
    files = data.get("files") if isinstance(data, dict) else None
    if (not isinstance(data, dict) or data.get("generator") != OUTPUT_GENERATOR or not isinstance(files, dict)
            or not all(is_asset_name(k) and isinstance(v, str) for k, v in files.items())):
        raise PackagingError([f"{path}: not a manifest written by this script"])
    return files


def write_output_manifest(output_dir: Path) -> None:
    files = {path.name: sha256_file(path) for path in sorted(output_dir.iterdir())}
    content = json.dumps({"generator": OUTPUT_GENERATOR, "files": files}, indent=2, sort_keys=True)
    (output_dir / OUTPUT_MANIFEST).write_text(content + "\n", encoding="utf-8")


def check_output_location(root: Path, output_dir: Path) -> None:
    """Refuse an output folder whose replacement could delete or overwrite anything not built here."""
    output = output_dir.resolve()
    for folder in SOURCE_FOLDERS:
        source = (root / folder).resolve()
        if output.is_relative_to(source) or source.is_relative_to(output):
            raise PackagingError([f"{output_dir}: the output folder must be outside the {folder} directory "
                                  "and must not contain it"])
    if output_dir.is_symlink() or (output_dir.exists() and not output_dir.is_dir()):
        raise PackagingError([f"{output_dir}: exists and is not a folder"])
    if not output_dir.is_dir():
        return
    entries = sorted(output_dir.iterdir(), key=lambda entry: entry.name)
    if not entries:
        return
    if not (output_dir / OUTPUT_MANIFEST).is_file() or (output_dir / OUTPUT_MANIFEST).is_symlink():
        raise PackagingError([f"{output_dir}: is not empty and was not created by this script (no {OUTPUT_MANIFEST}); "
                              "nothing in it was changed. Choose a new or empty output folder."])
    recorded = read_output_manifest(output_dir)
    problems: list[str] = []
    for entry in entries:
        if entry.name == OUTPUT_MANIFEST:
            continue
        if entry.name not in recorded:
            problems.append(f"{entry.name} (not created by this script)")
        elif entry.is_symlink() or not entry.is_file():
            problems.append(f"{entry.name} (no longer a regular file)")
        elif sha256_file(entry) != recorded[entry.name]:
            problems.append(f"{entry.name} (changed since it was built)")
    if problems:
        raise PackagingError([f"{output_dir}: replacing it would delete or overwrite {', '.join(problems)}; "
                              "nothing in it was changed. Move those files out, or choose another output folder."])


def replace_output(staging: Path, output_dir: Path) -> None:
    """Move staging to output_dir, keeping the previous output_dir until the move has succeeded."""
    if not output_dir.exists():
        os.replace(staging, output_dir)
        return
    holder = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.previous-", dir=output_dir.parent))
    backup = holder / output_dir.name
    os.replace(output_dir, backup)
    try:
        os.replace(staging, output_dir)
    except OSError as exc:
        try:
            os.replace(backup, output_dir)
        except OSError as restore_exc:
            raise PackagingError([f"{output_dir}: replacement failed ({exc}) and the previous files could not "
                                  f"be restored ({restore_exc}); they are in {backup}"]) from None
        shutil.rmtree(holder)
        raise PackagingError([f"{output_dir}: replacement failed ({exc}); the previous files were restored"]) from None
    shutil.rmtree(holder)


def build(root: Path, output_dir: Path) -> Items:
    check_output_location(root, output_dir)
    items = discover(root)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.staging-", dir=output_dir.parent))
    try:
        for skill in items.skills:
            write_archive(skill, staging / skill.asset)
        for document in items.documents:
            (staging / document.asset).write_bytes(document.content)
        write_output_manifest(staging)
        verify(root, staging)
        check_output_location(root, output_dir)  # again, in case the folder changed during the build
        replace_output(staging, output_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return items


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build the files of a release from skills/, rules/, "
                                                 "prompt-templates/ and profiles/, or verify them.")
    parser.add_argument("command", choices=("build", "verify"))
    parser.add_argument("--output", required=True, type=Path, help="folder for the release files")
    parser.add_argument("--root", type=Path, default=REPO_ROOT,
                        help="folder that holds skills/, rules/, prompt-templates/ and profiles/ "
                             "(default: this repository)")
    parser.add_argument("--expected-files", type=Path, help="verify only: NUL-separated file list, e.g. from "
                                                            "`git ls-files -z -- skills rules prompt-templates profiles`")
    options = parser.parse_args(arguments)
    if options.expected_files and options.command != "verify":
        parser.error("--expected-files is used with verify")

    try:
        if options.command == "build":
            items = build(options.root, options.output)
            for skill in items.skills:
                for path in skill.excluded:
                    print(f"left out skills/{skill.name}/{path.as_posix()}")
        else:
            items = verify(options.root, options.output, options.expected_files)
        for skill in items.skills:
            print(f"ok   {skill.asset} ({len(skill.files)} files)")
        for document in items.documents:
            print(f"ok   {document.asset}")
        counts = [f"{len(items.skills)} skills"]
        counts += [f"{sum(d.folder == folder for d in items.documents)} {label}"
                   for folder, label in ((RULES, "rules"), (PROMPTS, "prompt templates"), (PROFILES, "profiles"))]
        print(f"\n{', '.join(counts)} {'written to' if options.command == 'build' else 'verified in'} {options.output}")
    except PackagingError as exc:
        for message in exc.messages:
            print(f"FAIL {message}")
        print(f"\n{options.command} failed: no release files were {'written' if options.command == 'build' else 'accepted'}")
        return 1
    except OSError as exc:
        print(f"FAIL {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
