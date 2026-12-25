"""Tests for the operator playbooks in docs/playbooks/.

- Every playbook has the nine required sections, each exactly once and not empty.
- The playbook index (docs/playbooks/README.md) links every playbook.
- Every relative link in the playbooks points at a file or folder that exists in the repository, and
  every #fragment into a Markdown file names a heading of that file (GitHub heading anchors). Links are checked against the current tree, so a
  link to a file that another change has not added yet fails here until it exists.

The repository is only read. Run: python -m unittest tests.test_playbooks
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOKS = ROOT / "docs" / "playbooks"

SECTIONS = ["Operator", "Evidence", "Choices", "Actions", "Exceptions", "Approvals", "Escalation",
            "Completion checks", "Worked case"]
EXPECTED_PLAYBOOKS = ["review-selection.md", "evidence-selection.md", "memory-and-context-boundaries.md",
                      "action-approval.md", "result-verification.md", "agent-data-access.md"]

LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
HTML_ANCHOR = re.compile(r"<a\s+(?:id|name)=\"([^\"]+)\"", re.IGNORECASE)


def prose_lines(text: str) -> list[tuple[int, str]]:
    """(line number, line) outside fenced code blocks, with inline code spans removed."""
    lines, fence = [], None
    for number, line in enumerate(text.split("\n"), start=1):
        opening = FENCE.match(line)
        if fence is None and opening:
            fence = opening.group(1)
            continue
        if fence is not None:
            if line.strip().startswith(fence[0] * len(fence)) and not line.strip().strip(fence[0]):
                fence = None
            continue
        lines.append((number, INLINE_CODE.sub("", line)))
    return lines


def heading_slug(heading: str) -> str:
    """The anchor GitHub generates for a Markdown heading (without the duplicate suffix)."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)      # links and images keep their text
    text = re.sub(r"<[^>]+>", "", text).replace("`", "").replace("*", "")
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    found: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in prose_lines(path.read_text(encoding="utf-8")):
        found.update(HTML_ANCHOR.findall(line))
        match = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if match:
            slug = heading_slug(match.group(2))
            seen = counts.get(slug, 0)
            counts[slug] = seen + 1
            found.add(slug if seen == 0 else f"{slug}-{seen}")
    return found


def link_problems(path: Path, root: Path = ROOT) -> list[str]:
    problems = []
    for number, line in prose_lines(path.read_text(encoding="utf-8")):
        for target in LINK.findall(line):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE):       # http:, https:, mailto:
                continue
            where = f"{path.relative_to(root)}:{number}: {target}"
            file_part, _, fragment = target.partition("#")
            resolved = (path.parent / unquote(file_part)).resolve() if file_part else path
            try:
                resolved.relative_to(root)
            except ValueError:
                problems.append(f"{where} (outside the repository)")
                continue
            if not resolved.exists():
                problems.append(f"{where} (missing: {resolved.relative_to(root)})")
            elif fragment and resolved.suffix == ".md" and unquote(fragment) not in anchors(resolved):
                problems.append(f"{where} (no heading anchor #{fragment} in {resolved.relative_to(root)})")
    return problems


def sections(text: str) -> dict[str, list[str]]:
    """Body lines of each level-2 section, by heading; a repeated heading is kept under a numbered key."""
    result: dict[str, list[str]] = {}
    current = None
    for _, line in prose_lines(text):
        match = re.match(r"^## (.+?)\s*$", line)
        if match:
            current = match.group(1)
            while current in result:
                current += " (again)"
            result[current] = []
        elif current is not None:
            result[current].append(line)
    return result


def playbook_files() -> list[Path]:
    return sorted(p for p in PLAYBOOKS.glob("*.md") if p.name != "README.md")


class PlaybookSectionsTest(unittest.TestCase):
    def test_expected_playbooks_exist(self) -> None:
        missing = [name for name in EXPECTED_PLAYBOOKS if not (PLAYBOOKS / name).is_file()]
        self.assertEqual(missing, [], "playbooks not found in docs/playbooks/")

    def test_every_playbook_has_the_nine_sections(self) -> None:
        self.assertTrue(playbook_files(), "no playbooks found")
        for path in playbook_files():
            with self.subTest(playbook=path.name):
                found = sections(path.read_text(encoding="utf-8"))
                for name in SECTIONS:
                    self.assertIn(name, found, f"{path.name}: missing section '## {name}'")
                    self.assertNotIn(f"{name} (again)", found, f"{path.name}: section '## {name}' appears twice")
                    body = [line for line in found[name] if line.strip()]
                    self.assertTrue(body, f"{path.name}: section '## {name}' is empty")

    def test_index_links_every_playbook(self) -> None:
        index = (PLAYBOOKS / "README.md").read_text(encoding="utf-8")
        linked = {target.partition("#")[0] for _, line in prose_lines(index) for target in LINK.findall(line)}
        for path in playbook_files():
            with self.subTest(playbook=path.name):
                self.assertIn(path.name, linked, f"docs/playbooks/README.md does not link {path.name}")


class LinkTest(unittest.TestCase):
    def test_relative_links_resolve(self) -> None:
        files = [PLAYBOOKS / "README.md", *playbook_files()]
        problems = [problem for path in files if path.is_file() for problem in link_problems(path)]
        self.assertEqual(problems, [], "broken relative links:\n" + "\n".join(problems))

    def test_slug_rules(self) -> None:
        self.assertEqual(heading_slug("Claude Code and AGENTS.md"), "claude-code-and-agentsmd")
        self.assertEqual(heading_slug("2. Stop conditions in the repository's forms"),
                         "2-stop-conditions-in-the-repositorys-forms")
        self.assertEqual(heading_slug("[Preserve Task Scope](preserve-task-scope.md)"), "preserve-task-scope")
        self.assertEqual(heading_slug("Worked example: Preserve Task Scope"), "worked-example-preserve-task-scope")

    def test_link_checker_reports_broken_links(self) -> None:
        # The checker itself must report a missing file and a missing heading, and skip external URLs.
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp).resolve() / "page.md"
            page.write_text("# Page\n\n[a](page.md#page) [b](missing.md) [c](page.md#nope) [d](https://example.com/x.md)\n"
                            "\n```text\n[e](inside-code.md)\n```\n", encoding="utf-8")
            problems = link_problems(page, Path(tmp).resolve())
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("missing.md", problems[0])
        self.assertIn("#nope", problems[1])


if __name__ == "__main__":
    unittest.main()
