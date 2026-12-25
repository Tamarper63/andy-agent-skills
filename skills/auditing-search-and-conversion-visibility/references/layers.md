# The four layers, their inputs and their limits

Source: the SEO discoverability and conversion visibility guide of the [Andy Agent Lab site](https://www.andyagentlab.com/library/). It keeps search visibility apart from measurement visibility, supplied evidence apart from live evidence, and implementation evidence apart from reporting evidence. This skill splits measurement into three layers so that each claim names the only evidence that can support it.

| Layer | Question | Input (format) | Produced by | It can show | It cannot show |
| --- | --- | --- | --- | --- | --- |
| Discoverability | Can search engines find and index the page? | `andy-agent-skills/page-signals` | `reviewing-website-seo` (its page-signal extraction) | page-level indexability: `noindex`, meta robots, canonical, title, headings, structured data | that a page is indexed or ranks; robots.txt and sitemap problems (they are in the SEO report) |
| Tracking implementation | Does the code send the step's event? | `andy-agent-skills/tracking-inventory` | `auditing-ga4-funnel-tracking` (static code) | where an event is sent in code, with `file:line` | that the event fires, or that GA4 receives it; tags configured only in a tag manager |
| Observed events | Did the event fire in a captured session? | `andy-agent-skills/observed-events` | `auditing-ga4-funnel-tracking` from a supplied HAR, DebugView export or network log | the events seen in that evidence and how often | events in sessions that were not captured |
| Reported conversions | What does GA4 report? | a GA4 report export: CSV, or `andy-agent-skills/reported-events` JSON | supplied by the user | the count the export lists for an event | whether the count is correct, or why |

The guide's evidence thresholds apply: "indexed" needs search-console data, live search evidence or another explicit source; "event collected" needs implementation, debug-view, network or export evidence. Without them, the claim is `NOT VERIFIED`.

## Formats consumed

`page-signals` (the pages' indexability signals; `url` and `robots_txt` are present when the site's base URL and robots.txt were inspected):

```json
{"format": "andy-agent-skills/page-signals",
 "pages": [{"page": "/pricing", "title": "Plans", "meta_description": "...", "canonical": "https://example.test/pricing",
            "robots": "index,follow", "h1": ["Plans"], "hreflang": [], "structured_data_types": ["Product"], "noindex": false}]}
```

`tracking-inventory` (the events the code sends, from a static reading of the code); events whose name the code computes are listed under `dynamic_events`, and `config` and `gtm_containers` are read too (see the field table below):

```json
{"format": "andy-agent-skills/tracking-inventory",
 "events": [{"name": "purchase", "params": ["transaction_id", "value", "currency"], "file": "js/checkout.js", "line": 9, "kind": "gtag"}]}
```

`observed-events` (the events in a supplied HAR, DebugView export or network log; one entry per event name, endpoint and recording, so counts are summed). Each entry has `pages`, the path of the page each hit was sent from (the gtag `dl` field, without host, query or fragment) with its hit count, and `hits_without_page`, the hits with no usable page (Measurement Protocol hits, and paths withheld because they may hold personal data). The join counts each page for the step whose page it matches. An entry may instead carry `params.page_location` (a string, or a list of the values seen) when the event was sent with a `page_location` event parameter; such an entry is matched by those values:

```json
{"format": "andy-agent-skills/observed-events",
 "events": [{"name": "page_view", "count": 4, "params": {}, "source": "session.har",
             "pages": [{"path": "/", "count": 3}], "hits_without_page": 1}]}
```

`reported-events` (JSON form of a report export; a CSV export works directly):

```json
{"format": "andy-agent-skills/reported-events", "events": [{"name": "purchase", "count": 41}], "period": "2026-11-01/2026-11-30", "source": "ga4-events.csv"}
```

A CSV export: lines that start with `#` are skipped; the first other line is the header; the event name and count columns default to `Event name` and `Event count` and can be named with `--name-column` and `--count-column` (in the workflow, `name_column` and `count_column` of the reported-conversions handoff). Counts may use `,` as a thousands separator. A CSV without the two columns is refused. A row whose count is not a whole number (for example `(not set)`) is rejected and listed with its row number; the other rows are kept, and an event with a rejected row is reported as `unknown`. The exact column names of a given GA4 export are NOT VERIFIED here: check the header of the file you were given.

When a `format` field is present it must match; when it is absent, the list field (`pages` or `events`) must be.

### Fields, for a file written by hand

When no installed specialist has a script for a layer (none has in this release), write its file by hand from the inspected material with these fields; the join reads nothing else, and `handoff` refuses a field of the wrong shape. Set `extracted_by` to `hand` in the layer's handoff.

| Format | Field | Required | Shape and meaning |
| --- | --- | --- | --- |
| `page-signals` | `pages[].page` | yes | the page's path or file, such as `/pricing` or `pricing.html` |
| | `pages[].noindex` | yes | `true` when a robots meta tag or header says `noindex` |
| | `pages[].url`, `robots`, `canonical` | no | the page's URL; the robots meta value; the canonical URL |
| | `pages[].robots_txt` | no | `null`, or `{"allowed": true or false, "rule": "Disallow: /x"}` for the page's URL under robots.txt |
| `tracking-inventory` | `events[].name` | yes | the literal event name, or `null` when the code computes it |
| | `events[].file`, `events[].line` | yes | where the event is sent; `line` is a whole number |
| | `events[].params`, `kind` | no | the parameter names; `gtag` or `dataLayer` |
| | `config` | no | each `gtag('config', ...)` call: `{"file", "line", "params": [names]}`; it sends `page_view` unless `send_page_view` is in `params` |
| | `dynamic_events` | no | each send whose event name is computed: `{"file", "line"}` |
| | `gtm_containers` | no | the Google Tag Manager container ids found, such as `["GTM-ABC123"]` |
| `observed-events` | `events[].name`, `events[].count` | yes | the event name and its number of hits, a whole number |
| | `events[].pages`, `hits_without_page` | no | the hits per page path, `[{"path": "/checkout", "count": 2}]`, and the hits with no page; together they add up to `count` |
| | `events[].params.page_location` | no | instead of `pages`: the page URL or URLs the event was sent with |
| | `events[].source` | no | the recording the hits came from |

## Handoffs of the workflow

Every path is absolute. [join_visibility_layers.py](../scripts/join_visibility_layers.py) `handoff --step <step>` checks one handoff; `assemble` checks them all again and computes the final result from them.

`define-funnel.json` names the funnel and, for each of the four layers, the evidence supplied or the reason there is none. The funnel of the final result is always this file; a layer listed with evidence needs its handoff, and a layer listed as unavailable may not have one:

```json
{"funnel_file": "/abs/work/funnel.json",
 "layers": {"discoverability": {"evidence": "the site repository"},
            "tracking": {"evidence": "the site repository"},
            "observed": {"evidence": "/abs/evidence/session.har"},
            "reported": {"unavailable": "no GA4 export was supplied"}}}
```

| Step | Handoff fields |
| --- | --- |
| `discoverability` | `report_file` (the SEO report, unchanged, not empty), `page_signals_file`, `findings` (each with a unique `id`; `summary` or `recommendation` is shown; a `path:line` locator in a finding must also be cited in the report), optional `extracted_by` |
| `tracking-implementation` | `report_file` (the GA4 report, unchanged, not empty), `tracking_inventory_file`, `findings` (as above), optional `extracted_by` |
| `observed-events` | `observed_events_file`, `sources` (the absolute paths of the HAR, DebugView export or network log the events came from), optional `extracted_by` |
| `reported-conversions` | `report_export_file` (CSV or `reported-events` JSON), `period`, optional `name_column` and `count_column`. When the export states its own period (the `period` of a `reported-events` JSON, or the `# Start date:` and `# End date:` lines of a GA4 CSV), `period` must cover the same days, written as `YYYY-MM-DD/YYYY-MM-DD`, `YYYY-MM-DD` or a whole month `YYYY-MM` (or the export's own text); a different period is refused. |

`extracted_by` is `script` (the default) when the specialist's script wrote the data file, and `hand` when it was written from the inspected material; the result's list of layers shows a hand-written file as `written by hand`.

The final result (`final.json`, format `andy-agent-skills/visibility-result`, never written by hand) holds the join per step, the mismatches and the types not checked, the rejected export rows, the SEO findings and the tracking findings apart, every evidence gap, and `inputs`: the role, path and SHA-256 of every file it was computed from (define-funnel, funnel, handoffs, reports, data files, collection evidence, export). `final.md` is the same result as Markdown. `assemble --verify` recomputes both and compares them byte for byte with the delivered files; `--answer` also requires the answer to contain `final.md` unchanged. When every layer is unavailable, the result is the stop: `INSUFFICIENT_EVIDENCE: ...` followed only by gap records.

## Funnel definition (written in the first step)

```json
{"steps": [
  {"id": "landing", "page": "/", "expected_event": "page_view", "conversion": false},
  {"id": "pricing", "page": "/pricing", "expected_event": "view_item", "conversion": false},
  {"id": "purchase", "url_pattern": "/checkout/*", "expected_event": "purchase", "conversion": true}
]}
```

`page` is matched exactly and `url_pattern` with shell-style wildcards, both after normalizing: scheme, host, query and fragment removed; `index.html` and `.html` removed; no trailing slash. `/pricing`, `pricing.html` and `https://example.test/pricing/` are the same page.

## Join rules

- Discoverable: `yes` when every matching page is indexable, `no` when none is (`noindex: true`, `noindex` in `robots`, or `robots_txt.allowed: false` when the extraction had robots.txt and a base URL), `unknown` when mixed, when no page matches or when the step names no page. A page matches by its file path or its `url`. A canonical that points elsewhere is noted, not decided.
- Tracked in code: `yes` with each `file:line`. For `page_view`, also `yes` when a `gtag('config')` call is in the inventory, because the config command sends a pageview by default ([Google Analytics: Measure pageviews, "Default behavior"](https://developers.google.com/analytics/devguides/collection/ga4/views?client_type=gtag), a vendor statement about its own tag), and `unknown` when a config sets `send_page_view`, whose value a code scan cannot read. `unknown` when the event is not a literal name but some names are computed (`dynamic_events`), or when a GTM container is present (its tags are not in code); otherwise `no`.
- Observed, bound to the step (in the supplied evidence only):
  - An entry with a page location counts for a step only when one of its locations matches the step's page or pattern. `yes` with the count and sources; when an entry also lists other pages, its count may include hits on them, and the note says so.
  - An entry without a page location counts by event name only when no other funnel step expects the same event; the note says the count is event-wide. When several steps expect the event (for example `page_view` on every page), the value is `unknown`: the evidence does not show which page sent it.
  - `no` when the event was not seen, or seen only on other pages (the note names them). A step without a page or pattern counts the event's total, and the note says so.
- Reported: the summed count of the event in the export (the export's total, not limited to the step's page; the note says so); `unknown` when the export does not list the event or a row of the event was rejected.
- A layer without input is `UNAVAILABLE` for every step; the other layers keep their results. With no layer input at all, `join` refuses and `assemble` gives the stop.

Mismatches, only between available layers: `tracked_not_observed` (the step's event is in code but was not observed), `observed_not_tracked` (an observed event whose tracked value would be `no`: not in the inventory, not a computed name, no GTM container; tied to each step whose `observed` value is `yes` for it, with that step's evidence, and to no step when no step's evidence shows it, for example an event outside the funnel or one that several steps expect and that was seen without a page location), `reported_without_observed` (a conversion step has a reported count above 0 but no observed event). A mismatch is a lead for investigation: the captured session may not have reached the step, or a tag manager may send the event. The output lists the mismatch types it could not check.
