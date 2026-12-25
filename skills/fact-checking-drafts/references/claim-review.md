# Claim review rules

The judgment rules of the fact check: which evidence counts, how each claim is classified and how a citation is audited. The ledger format is in [ledger-format.md](ledger-format.md).

## Evidence boundary

Choose one boundary per run by what the draft's claims must prove, not by file names. Do not mix boundaries.

| Boundary | Use when | Evidence | Locator |
| --- | --- | --- | --- |
| `artifacts` | The claims are about supplied material: files, pasted text, logs, screenshots, a repository. | Only the supplied material. Prior knowledge, memory, earlier chat and the web are not evidence. | File and line range, page, section or snippet label. |
| `authoritative` | The claims are public facts that need authoritative sources with visible citations. | Standards, official documentation, peer-reviewed papers, textbooks, laws, recognized institutions. A secondary source only as context, or when it is the best admissible source for that claim, labelled as such. | DOI, standard id and clause, document title with version and section, edition and page, URL with section and date. |
| `web` | The claims are current or niche public facts that need a web search and a citation per claim. | Inspected pages, primary and official first. Search snippets alone are not evidence. | URL with section or heading, plus the publication or update date. |

- Infer the boundary from the request and the material. A draft with supplied source files and no request for outside sources uses `artifacts`. Ask with `NEEDS INPUT: <question>` only when two boundaries fit and the choice changes the result.
- Public sources do not prove local state (what a file, system or configuration here contains), and local files do not prove public facts unless they are copies of the authoritative source.
- `web` recency: search the last 30 days first, then the last 12 months and say so. An older source counts when it is still the one in force (a standard, a law, the documentation of the current version); check that nothing replaced it and state that check. Distinguish publication, update, event and effective dates.
- Without browsing, `web` and `authoritative` work only from sources the user supplied; record `BROWSING_UNAVAILABLE` in the limits.
- Do not claim that a search or retrieval happened unless it did.

### Academic mode

`academic` keeps the same claims and statuses and changes the output and the source rules: formal register; sections `1) VERIFIED` (each Supported, Incorrect, Incomplete or Disputed claim with its status and evidence), `2) NOT VERIFIED` (each Unclear or Not verified claim with its status, answer and any evidence, then the gap record of every claim that has one), `3) CONFIDENCE`, `4) NEXT STEPS`; an overall confidence and a score for each core Supported claim. Use `authoritative` for claims about the world and `artifacts` for claims about supplied material; `web` is not an academic boundary (use web search to find sources, then apply the `authoritative` rules). Treat an ambiguous sentence as a claim about the world. User-provided, uncited and ambiguous claims go under NOT VERIFIED.

## Claims

- Extract atomic, checkable claims: names, dates, sequences, numbers, versions, definitions, what a source or document says, product or technical behavior, research findings, cause and effect, and recommendations that depend on evidence. Skip style and opinion unless it implies a factual claim.
- One claim per fact. Split "Version 4.2 added offline mode in March" into the version claim and the date claim.
- Mark a claim `core` when the draft's main point, or the answer the user asked for, depends on it. Everything else is secondary.
- Record where each claim is in the draft (`L12`, `L12-L14`, or a section name).

## Verification questions and independent answers

The method is factored Chain-of-Verification (Dhuliawala et al., "Chain-of-Verification Reduces Hallucination in Large Language Models", arXiv:2309.11495 v2, 2023): draft, plan verification questions, answer them independently "so the answers are not biased by other responses" (abstract), then write the final response from the answers. The paper describes joint, 2-step, factored and factor+revise variants (§3.3) and reports that factored and 2-step CoVe improve over joint CoVe in its experiments (§4.3). Its results are bounded to the tasks it tested.

- Write one narrow question per claim that the evidence can answer: "Which version do the release notes list for offline mode?", not "Is the draft correct?". Questions that only ask for agreement with the draft (`Is this correct?`, `Does this sound right?`, `Can you verify the whole response?`) are refused by the check.
- Answer each question without the draft's wording in view. In Claude Code, give a subagent only the questions file and the permitted sources; otherwise answer the questions one at a time from the sources. Never use the draft as evidence for itself, including a draft sentence that cites another draft sentence.
- Record the answer, then compare it with the claim and set the status.

## Statuses

Use these exact English tokens in the ledger and the report, whatever the report language.

| Status | Meaning | Ledger needs | Report effect |
| --- | --- | --- | --- |
| `Supported` | The evidence states the claim, at its stated strength and scope. A condition or limit the source adds that the claim does not contradict goes in the note, not in the status. | Evidence. | Claim may stay. |
| `Incorrect` | The evidence contradicts the claim. | Evidence. Correction only when requested. | Claim must be corrected or removed. |
| `Incomplete` | The evidence supports only part of the claim, or the claim drops a condition, limit or qualifier the source states and, as written, asserts or implies something that condition excludes. | Evidence and a gap record for the missing part. | Claim must be qualified. |
| `Disputed` | Two authoritative sources materially disagree. | Evidence from at least two different sources, one per side, and a gap record. | Both sides cited; marked `DISPUTED`. |
| `Unclear` | The claim is too vague or ambiguous to test as written. | Gap record. | Claim must be narrowed or rewritten. |
| `Not verified` | Every permitted, reachable source was checked and none establishes the claim, or a source could not be reached. | Gap record. | Claim marked not verified, removed or weakened. |

- **Dropped conditions.** Ask whether the claim as written asserts or implies something the source's condition excludes. "Any user can export" where the source says "owners can export" does: `Incomplete`. "The import tool accepts CSV and JSON files" where the source adds "up to 10 MB" does not: `Supported`, with the limit in the note.
- **Other names.** Search under other names for the same thing, but count another name as the same thing only when the permitted evidence says so (a definition, a glossary entry, a statement that the two are equal). Without that statement the claim is `Not verified`, and the gap's `would_establish` names the missing equivalence. That two terms usually mean the same is general knowledge, not evidence under `artifacts`.

A gap record has `checked` (the sources checked), `result` (`UNAVAILABLE` when a permitted source could not be reached or opened, `NOT FOUND` when every permitted, reachable source was checked) and `would_establish` (the evidence that would settle the claim). `NOT ATTEMPTED` is refused: search all permitted material first, including other names for the same thing, related files and surrounding context. Reporting a gap for a claim the material proves is an error.

## Citation audit

Apply to every evidence entry, including citations the draft itself gives.

1. **Exact claim, not topic.** The quoted passage must state the claim at its strength and scope. A source about the same subject that does not state the claim leaves the claim `Not verified` (or `Incomplete`), whatever the draft cites.
2. **No source laundering.** A weak source does not prove a strong claim. A blog, forum, search snippet, marketing page or generated summary does not count as an authoritative source.
3. **Date and version fit.** The source applies to the version, date and jurisdiction the claim is about. A source for another version is a finding, not support.
4. **Vendor statements (D5).** A vendor source proves only what the vendor states about its own product. Performance, security and comparison claims need an independent source, or they are `Not verified`.
5. **Vendor scope.** For claims about one vendor's products, documentation or policies, prefer that vendor's official sources unless the user broadens the scope.
6. **Disagreement.** When authoritative sources conflict, check whether the conflict comes from different dates, versions, jurisdictions or definitions before calling it `Disputed`.
7. **Quotes.** Quote at most 25 words per evidence entry, verbatim. Keep the original language.

## Overall result and stop

The renderer computes the overall result from the core claims only:

| Core claims | Result |
| --- | --- |
| all `Supported` | every core claim is Supported |
| any `Incorrect` | at least one core claim is Incorrect |
| none `Incorrect`, any `Not verified` or `Unclear` | not established |
| otherwise (`Incomplete` or `Disputed` present) | qualified |

- `per-claim` request (the default): report every claim, its status and evidence, and a gap record for each unsettled claim. Unverified claims do not stop the report (decision D1).
- `overall-verdict` request (for example "Is this draft accurate?"): when the result is "not established", the report is a stop. Its first line is `INSUFFICIENT_EVIDENCE: overall verdict on the draft cannot be established`, followed only by the gap records of the core claims that are not established: no findings, no verdict and no confidence. A core `Incorrect` claim settles the verdict, so it never stops.

## Corrections

Without a request, report findings only and leave the draft unchanged. When corrections are requested, propose a replacement (or removal) per claim in the ledger's `correction` field. Never rewrite the draft silently. An `Incorrect` claim needs a proposed correction when corrections are requested.

## Confidence

Optional in general mode (whether this skill must report a score is an open owner decision); required in academic mode. Two final lines: `Confidence: N/100 (evidence strength, not a probability)` and `Basis: <what it rests on>`. The score rests on source quality, coverage of the core claims, agreement between sources and date or version fit. Never on a stop.
