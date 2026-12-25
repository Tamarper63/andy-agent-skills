# Fact-check ledger format

`andy-agent-skills/fact-check-ledger`, version 1. Strict JSON (no duplicate keys, UTF-8). `init` writes the top level; the agent fills `claims`, `confidence` and `limits`. Unknown fields are refused, so a misspelt field fails the check instead of being ignored.

```json
{
  "format": "andy-agent-skills/fact-check-ledger",
  "format_version": 1,
  "draft": {"path": "/abs/path/draft.md", "sha256": "<written by init>"},
  "boundary": "artifacts",
  "mode": "general",
  "request_type": "per-claim",
  "corrections_requested": false,
  "claims": [
    {
      "id": "C1",
      "text": "Larkspur Sync 4.3 added offline mode.",
      "location_in_draft": "L3",
      "core": true,
      "question": "Which release do the release notes list for offline mode?",
      "answer": "The release notes list offline mode under 4.2.0.",
      "status": "Incorrect",
      "evidence": [
        {"source": "release-notes.md", "locator": "L7-L9", "quote": "Offline mode: edit files without a connection."}
      ],
      "gap": null,
      "correction": null
    },
    {
      "id": "C2",
      "text": "Offline mode works on mobile.",
      "location_in_draft": "L4",
      "core": false,
      "question": "Which platforms do the release notes name for offline mode?",
      "answer": "No supplied file names the platforms.",
      "status": "Not verified",
      "evidence": [],
      "gap": {"checked": "release-notes.md; faq.md; docs/ (all files)", "result": "NOT FOUND",
              "would_establish": "a platform list for offline mode in the release notes or product documentation"},
      "correction": null
    }
  ],
  "confidence": {"score": 70, "basis": "Both core claims checked against the release notes; one secondary claim has no source."},
  "limits": ["The screenshots were not part of the supplied material."]
}
```

## Fields

| Field | Rule |
| --- | --- |
| `draft` | Written by `init`: absolute path and SHA-256. A changed or missing draft makes the ledger stale. Save a pasted draft to a file first, verbatim. |
| `boundary` | `artifacts`, `authoritative` or `web`. Academic mode refuses `web`. |
| `mode` | `general` or `academic`. |
| `request_type` | `per-claim` (default) or `overall-verdict`. |
| `corrections_requested` | `true` only when the user asked for corrections (`--corrections`). |
| `claims[].id` | Unique, for example `C1`. |
| `claims[].location_in_draft` | `L12`, `L12-L14`, `lines 12-14`, or a section name. Line locators must exist in the draft. |
| `claims[].core` | `true` or `false`. At least one claim is core. |
| `claims[].question` | One narrow verification question. Questions that only ask for agreement with the draft, or repeat the claim, are refused. |
| `claims[].answer` | The independent answer, written from the evidence. |
| `claims[].status` | `Supported`, `Incorrect`, `Incomplete`, `Disputed`, `Unclear` or `Not verified`, exactly. |
| `claims[].evidence` | Required for `Supported`, `Incorrect`, `Incomplete` and `Disputed`. `Disputed` needs two different sources: two names of one local file (a hard link, a symlink, a relative and an absolute path) count once. Two separate files count as two sources; the check does not show that they report independently. |
| `claims[].gap` | Required for `Incomplete`, `Disputed`, `Unclear` and `Not verified`; `null` otherwise. `result` is `UNAVAILABLE` or `NOT FOUND`. |
| `claims[].correction` | A proposed replacement or removal; only when `corrections_requested`, never on a `Supported` claim, required on an `Incorrect` claim. Otherwise `null`. |
| `claims[].confidence` | Optional integer 0-100, only on a `Supported` claim; required on each core `Supported` claim in academic mode. |
| `confidence` | `null` or `{"score": 0-100, "basis": "..."}`; required in academic mode. Not rendered on a stop. |
| `limits` | Strings: material not reviewed, sources unavailable, browsing status. |

## Evidence entries

| Field | Rule |
| --- | --- |
| `source` | A file path (relative to `--root` or absolute), a URL, or a citation such as a standard clause or DOI. Under `artifacts`, only existing supplied files under `--root`. The draft is refused under any name (relative, `..`, absolute, symlink or hard link); a separate file with the draft's exact bytes passes with a warning. |
| `locator` | Required. `L10`, `L10-L12`, `lines 10-12` or `p. 3`, `pp. 3-4` are checked mechanically; any other text (`§2.1 Scope`) is kept as written. |
| `quote` | Verbatim, at most 25 words. |
| `snapshot` | Optional local text file holding the fetched page or the extracted text of a non-text file. |

What `check` verifies for each entry:

- **Local text file:** the quote occurs in the file (whitespace and line breaks ignored, case kept); with a line or page locator, inside those lines or pages (pages are separated by form feeds). A range outside the file fails.
- **Local non-text file (PDF, image):** a `snapshot` with its text is required; the quote must occur in the snapshot.
- **URL or citation with a snapshot:** the quote must occur in the snapshot. The report notes that the quote was checked against the snapshot, not the live source.
- **URL or citation without a snapshot:** a warning, and the report lists the quote as not mechanically verified.
