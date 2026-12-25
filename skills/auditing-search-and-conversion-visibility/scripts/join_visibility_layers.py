#!/usr/bin/env python3
"""Join four kinds of visibility evidence per funnel step, keeping each layer and its source apart.

Standard library only; Python 3.9 or later. Run with absolute paths (references/layers.md describes the
inputs and what each layer can and cannot show).

Usage:
    python3 join_visibility_layers.py join --funnel FUNNEL.json --out-json JOIN.json --out-md JOIN.md
            [--page-signals PAGES.json] [--tracking-inventory INVENTORY.json]
            [--observed-events OBSERVED.json] [--reported EXPORT.csv|EXPORT.json]
            [--name-column "Event name"] [--count-column "Event count"] [--json]
    python3 join_visibility_layers.py handoff --step STEP --handoff HANDOFF.json [--report REPORT.md] [--json]
    python3 join_visibility_layers.py assemble --define-funnel DEFINE-FUNNEL.json
            [--discoverability HANDOFF.json] [--tracking-implementation HANDOFF.json]
            [--observed-events HANDOFF.json] [--reported-conversions HANDOFF.json]
            --out-json FINAL.json --out-md FINAL.md [--verify] [--json]

Layers:
  discoverable  from andy-agent-skills/page-signals: yes when every matching page is indexable, no when
                none is (noindex, a robots noindex or a robots.txt disallow), unknown when mixed or when no
                page matches.
  tracked       from andy-agent-skills/tracking-inventory (static code): yes when the expected event is
                in the inventory (page_view also when a gtag config sends it by default); unknown when it
                is not but some event names are computed or a GTM container is present; otherwise no.
  observed      from andy-agent-skills/observed-events (HAR, DebugView or network evidence), bound to the
                step: an event entry with a `page_location` (or each page of its `pages` breakdown, with its
                count) counts for the step whose page it matches; an
                entry without one counts by event name only when no other step expects the same event
                (otherwise unknown). no when the event was not seen, or seen only on other pages.
  reported      from a GA4 report export (CSV, or andy-agent-skills/reported-events JSON): the event's
                total count, not limited to the step's page; unknown when the export does not list it or
                a row of the event was rejected. A CSV row whose count is not a whole number is rejected
                and listed; the other rows are kept. A count may group its digits in threes with one
                comma or space (`1,204`); `1,2,3` is rejected, not read as 123.
A layer whose input is not given is UNAVAILABLE for every step; the other layers keep their results.
A step without an expected event or a page is unknown for the layers that need it.

Mismatches (only between layers that are available):
  tracked_not_observed       the code sends the step's event, but the observed evidence does not show it;
  observed_not_tracked       an observed event is not in the tracking inventory; tied to each step whose
                             observed value shows it, else to no step;
  reported_without_observed  a conversion step has a reported count above 0, but no observed event.

join      writes the join as JSON (format andy-agent-skills/visibility-join) and Markdown, from data files
          given directly. Same inputs, same bytes.
handoff   checks one step's handoff: define-funnel (the funnel file and every layer's evidence or the
          reason it is missing), discoverability and tracking-implementation (the specialist report, not
          empty, and the data file), observed-events (the data file and the collection evidence it came from),
          reported-conversions (the export and its period; when the export states its own period, the
          `period` of a reported-events JSON or the `# Start date:` and `# End date:` lines of a GA4 CSV,
          the handoff's period must be the same days, or the counts would carry another period's label).
assemble  the workflow's final result, computed from the handoffs: the funnel is the one define-funnel
          names, each layer's data file is the one its handoff names, a layer define-funnel marks
          unavailable must have no handoff and a layer with evidence must have one. It joins the layers,
          keeps the SEO and tracking findings apart and lists every evidence gap (unavailable layers,
          rejected export rows). The result records the SHA-256 of every file it was computed from, so the
          same inputs give the same bytes. With --verify it writes nothing: it computes the result again
          and compares it with the files at --out-json and --out-md (exit 0 current, 1 stale).

Every output path is checked before anything is written: an output that is, or resolves to (relative
alias, symlink, hard link), any file the command reads (funnel, data files, handoffs, reports, collection
evidence, export), or the other output, is refused with a usage error. Outputs are replaced atomically and
never written through a symlink. Exit status: 0 pass, 1 refused (or stale), 2 usage, 3 an input could not
be read.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as _dt
import fnmatch
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import andy_common as common  # noqa: E402  (same folder; not a package)

JOIN_FORMAT = "andy-agent-skills/visibility-join"
RESULT_FORMAT = "andy-agent-skills/visibility-result"
LAYERS = ("discoverability", "tracking", "observed", "reported")
UNAVAILABLE = "UNAVAILABLE"
FORMATS = {"page-signals": ("andy-agent-skills/page-signals", "pages"),
           "tracking-inventory": ("andy-agent-skills/tracking-inventory", "events"),
           "observed-events": ("andy-agent-skills/observed-events", "events"),
           "reported-events": ("andy-agent-skills/reported-events", "events")}
# For each layer: the step that supplies it, the handoff field naming its data file, the data format
# (None: a report export, CSV or JSON) and whether the step has a specialist report.
LAYER_STEPS = {"discoverability": ("discoverability", "page_signals_file", "page-signals", True),
               "tracking": ("tracking-implementation", "tracking_inventory_file", "tracking-inventory", True),
               "observed": ("observed-events", "observed_events_file", "observed-events", False),
               "reported": ("reported-conversions", "report_export_file", None, False)}
STEP_LAYER = {step: layer for layer, (step, *_rest) in LAYER_STEPS.items()}
# What would make an unavailable layer available (the `Would establish` line of its gap record).
WOULD_ESTABLISH = {"discoverability": "the site's pages, templates, repository or URLs, for page signals",
                   "tracking": "the tracking code, a tag export or the repository, for a tracking inventory",
                   "observed": "a HAR file, DebugView export or network log of a session through the funnel",
                   "reported": "a GA4 report export of the events for a stated period"}


# How a layer's data file was produced: by the specialist's script, or by hand from the inspected material.
EXTRACTED_BY = ("script", "hand")


class Refused(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def normalize_page(value: str) -> str:
    """A page or URL as a comparable path: no scheme, host, query or fragment; no index.html or .html."""
    path = urlsplit(value.strip()).path if "://" in value else value.strip().split("?", 1)[0].split("#", 1)[0]
    if not path.startswith("/"):
        path = "/" + path
    if path.endswith("/index.html"):
        path = path[: -len("index.html")]
    elif path.endswith(".html"):
        path = path[: -len(".html")]
    if len(path) > 1:
        path = path.rstrip("/")
    return path or "/"


def check_format(data: object, kind: str) -> dict:
    expected, key = FORMATS[kind]
    if not isinstance(data, dict):
        raise Refused([f"{kind}: not a JSON object"])
    if "format" in data and data["format"] != expected:
        raise Refused([f"{kind}: format must be {expected}, found {data['format']!r}"])
    if not isinstance(data.get(key), list):
        raise Refused([f"{kind}: needs a `{key}` list ({expected})"])
    errors = []
    for number, item in enumerate(data[key], 1):
        if not isinstance(item, dict):
            errors.append(f"{kind}: entry {number} must be an object")
        elif kind == "page-signals":
            if not nonempty(item.get("page")):
                errors.append(f"{kind}: page {number} has no `page`")
            if not isinstance(item.get("noindex"), bool):
                errors.append(f"{kind}: page {number} needs `noindex` true or false")
            verdict = item.get("robots_txt")
            if verdict is not None and not (isinstance(verdict, dict) and isinstance(verdict.get("allowed"), bool)):
                errors.append(f"{kind}: page {number}: `robots_txt` must be null or an object with `allowed` true or false")
        elif kind == "tracking-inventory":
            if item.get("name") is not None and not isinstance(item.get("name"), str):
                errors.append(f"{kind}: event {number}: `name` must be a string, or null when it is not a literal")
            if not nonempty(item.get("file")) or not isinstance(item.get("line"), int):
                errors.append(f"{kind}: event {number} needs `file` and an integer `line`")
        else:
            if not nonempty(item.get("name")):
                errors.append(f"{kind}: event {number} has no `name`")
            if type(item.get("count")) is not int or item["count"] < 0:
                errors.append(f"{kind}: event {number} needs a whole `count` of 0 or more")
            elif kind == "observed-events":
                errors += page_breakdown_errors(item, f"{kind}: event {number}")
    if kind == "tracking-inventory":
        errors += inventory_extra_errors(data)
    if errors:
        raise Refused(errors)
    return data


def page_breakdown_errors(item: dict, where: str) -> list[str]:
    """The per-page breakdown of an observed-events entry must account for every hit of its `count`:
    hits a breakdown leaves out would otherwise vanish from the join."""
    if "pages" not in item and "hits_without_page" not in item:
        return []
    pages, rest = item.get("pages", []), item.get("hits_without_page", 0)
    if not isinstance(pages, list) or any(not isinstance(page, dict) or not nonempty(page.get("path"))
                                          or type(page.get("count")) is not int or page["count"] < 1 for page in pages):
        return [f"{where}: `pages` must be a list of objects, each with a `path` and a whole `count` of 1 or more"]
    if type(rest) is not int or rest < 0:
        return [f"{where}: `hits_without_page` must be a whole number of 0 or more"]
    total = sum(page["count"] for page in pages) + rest
    if total != item["count"]:
        return [f"{where}: the page counts and `hits_without_page` add up to {total}, not to `count` {item['count']}; "
                "every hit belongs to one page or to `hits_without_page`"]
    return []


def inventory_extra_errors(data: dict) -> list[str]:
    """The optional lists of a tracking inventory that the join reads besides `events`."""
    errors = []
    for key in ("config", "dynamic_events"):
        entries = data.get(key, [])
        if not isinstance(entries, list) or any(not isinstance(e, dict) or not nonempty(e.get("file"))
                                                or type(e.get("line")) is not int for e in entries):
            errors.append(f"tracking-inventory: `{key}` must be a list of objects, each with `file` and an integer `line`")
        elif key == "config" and any(not isinstance(e.get("params", []), list) for e in entries):
            errors.append("tracking-inventory: `params` of a `config` entry must be a list of parameter names")
    containers = data.get("gtm_containers", [])
    if not isinstance(containers, list) or any(not nonempty(c) for c in containers):
        errors.append("tracking-inventory: `gtm_containers` must be a list of container ids")
    return errors


# A count as an export writes it: digits, or digits in groups of three after a first group of one to three,
# all separated by the same comma or space (`1,204`, `1 204`). `1,2,3` is not a count.
COUNT = re.compile(r"^\d+$|^\d{1,3}(?P<sep>[, \u00a0])\d{3}(?:(?P=sep)\d{3})*$")
# A GA4 CSV export states its dates in comment lines before the header.
EXPORT_DATE = re.compile(r"^#\s*(?P<which>Start|End) date:\s*(?P<date>\d{8})\s*$", re.IGNORECASE)


def parse_count(value: object) -> int | None:
    raw = str(value or "").strip()
    return int(re.sub(r"[, \u00a0]", "", raw)) if COUNT.match(raw) else None


def period_range(value: object) -> tuple[str, str] | None:
    """A period as (first day, last day) in ISO form: `2026-11-01/2026-11-30`, `2026-11-01` or a whole month
    `2026-11`; None for any other text (it cannot be compared)."""
    text = str(value or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}", text):
            year, month = map(int, text.split("-"))
            return f"{text}-01", f"{text}-{calendar.monthrange(year, month)[1]:02d}"
        days = text.split("/")
        if len(days) in (1, 2) and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in days):
            for day in days:
                _dt.date.fromisoformat(day)
            return days[0], days[-1]
    except ValueError:
        return None
    return None


def period_conflict(stated: object, recorded: str | None) -> str | None:
    """Why the handoff's `period` does not describe the export's own period; None when they agree or the
    export states none. Ranges are compared as dates; other text only as the same words."""
    if recorded is None:
        return None
    a, b = period_range(stated), period_range(recorded)
    same = a == b if a and b else " ".join(str(stated).split()) == " ".join(recorded.split())
    return None if same else (f"`period` {stated!r} is not the period the export states ({recorded}); the result "
                              "would label the counts with another period: write the export's period")


def read_reported(path: Path, name_column: str, count_column: str) -> dict:
    """The export's events. A CSV row whose count is not a whole number is rejected and listed in
    `rejected_rows`; the other rows are kept. A CSV without the two columns is refused."""
    if path.suffix.lower() == ".json":
        data = check_format(common.read_json(path), "reported-events")
        stated = data.get("period")
        if stated is not None and not (isinstance(stated, str) and stated.strip()):
            raise Refused(["reported-events: `period` must be a non-empty string when given"])
        return {**data, "rejected_rows": [], "export_period": stated.strip() if stated else None}
    text = path.read_text(encoding="utf-8-sig")
    dates = {}
    for line in text.splitlines():
        match = EXPORT_DATE.match(line.strip())
        if match:
            day = match.group("date")
            dates[match.group("which").lower()] = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    stated = f"{dates['start']}/{dates['end']}" if {"start", "end"} <= set(dates) else None
    rows = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(rows)))
    if not reader.fieldnames or name_column not in reader.fieldnames or count_column not in reader.fieldnames:
        raise Refused([f"reported: the CSV header {reader.fieldnames} has no {name_column!r} and {count_column!r} columns; "
                       "name them with --name-column and --count-column"])
    events, rejected = [], []
    for number, row in enumerate(reader, 1):
        name = (row.get(name_column) or "").strip()
        count = parse_count(row.get(count_column))
        if not name:
            continue
        if count is None:
            rejected.append({"row": number, "event": name, "value": row.get(count_column),
                             "reason": "the count is not a whole number"})
            continue
        events.append({"name": name, "count": count})
    return {"format": FORMATS["reported-events"][0], "events": events, "source": path.name, "rejected_rows": rejected,
            "export_period": stated}


def check_funnel(data: object) -> list[dict]:
    if not isinstance(data, dict) or not isinstance(data.get("steps"), list) or not data["steps"]:
        raise Refused(["funnel: needs a non-empty `steps` list"])
    errors, seen = [], set()
    for number, step in enumerate(data["steps"], 1):
        if not isinstance(step, dict):
            errors.append(f"funnel: step {number} must be an object")
            continue
        sid = step.get("id")
        if not nonempty(sid) or sid in seen:
            errors.append(f"funnel: step {number} needs a unique `id`")
        seen.add(sid)
        if "page" in step and "url_pattern" in step:
            errors.append(f"funnel: step {sid} gives both `page` and `url_pattern`; give one")
        for key in ("page", "url_pattern", "expected_event"):
            if key in step and step[key] is not None and not nonempty(step[key]):
                errors.append(f"funnel: step {sid}: `{key}` must be a non-empty string")
        if not isinstance(step.get("conversion"), bool):
            errors.append(f"funnel: step {sid} needs `conversion` true or false")
    if errors:
        raise Refused(errors)
    return data["steps"]


def page_keys(page: dict) -> set[str]:
    """The normalized paths a page-signals entry answers to: its file path and, when known, its URL."""
    keys = {normalize_page(page["page"])}
    if nonempty(page.get("url")):
        keys.add(normalize_page(page["url"]))
    return keys


def robots_disallowed(page: dict) -> bool:
    verdict = page.get("robots_txt")
    return isinstance(verdict, dict) and verdict.get("allowed") is False


def robots_txt_text(page: dict) -> str:
    verdict = page.get("robots_txt")
    if not isinstance(verdict, dict):
        return "-"
    return "allowed" if verdict.get("allowed") else f"disallowed ({verdict.get('rule') or '-'})"


def discoverable(step: dict, pages: list[dict] | None) -> dict:
    if pages is None:
        return {"value": UNAVAILABLE, "evidence": [], "note": "no page-signals input"}
    if not step.get("page") and not step.get("url_pattern"):
        return {"value": "unknown", "evidence": [], "note": "the step names no page"}
    if step.get("page"):
        wanted = normalize_page(step["page"])
        matched = [p for p in pages if wanted in page_keys(p)]
    else:
        pattern = step["url_pattern"] if step["url_pattern"].startswith("/") else "/" + step["url_pattern"]
        matched = [p for p in pages if any(fnmatch.fnmatchcase(key, pattern) for key in page_keys(p))]
    if not matched:
        return {"value": "unknown", "evidence": [], "note": "no page of the page-signals input matches"}
    matched = sorted(matched, key=lambda p: normalize_page(p["page"]))
    blocked = [p for p in matched if p["noindex"] or "noindex" in str(p.get("robots") or "").lower() or robots_disallowed(p)]
    evidence = [f"page-signals: {p['page']} noindex={str(bool(p['noindex'])).lower()} robots={p.get('robots') or '-'} "
                f"robots.txt={robots_txt_text(p)} canonical={p.get('canonical') or '-'}" for p in matched]
    elsewhere = [p["page"] for p in matched if p.get("canonical") and normalize_page(p["canonical"]) != normalize_page(p["page"])]
    value = "no" if len(blocked) == len(matched) else "yes" if not blocked else "unknown"
    result = {"value": value, "evidence": evidence}
    if elsewhere:
        result["note"] = "canonical points to another URL for: " + ", ".join(elsewhere)
    elif value == "unknown":
        result["note"] = "some matching pages are noindex and some are not"
    return result


def tracked(step: dict, inventory: dict | None) -> dict:
    if inventory is None:
        return {"value": UNAVAILABLE, "evidence": [], "note": "no tracking-inventory input"}
    event = step.get("expected_event")
    if not event:
        return {"value": "unknown", "evidence": [], "note": "the step names no expected event"}
    events = inventory["events"]
    matched = sorted((e for e in events if e.get("name") == event), key=lambda e: (e["file"], e["line"]))
    if matched:
        return {"value": "yes", "evidence": [f"{e['file']}:{e['line']} ({e.get('kind') or '-'})" for e in matched]}
    configs = sorted((c for c in inventory.get("config") or [] if isinstance(c, dict) and c.get("file")),
                     key=lambda c: (c["file"], c.get("line") or 0))
    if event == "page_view" and configs:
        evidence = [f"{c['file']}:{c.get('line')} (gtag config)" for c in configs]
        if any("send_page_view" in (c.get("params") or []) for c in configs):
            return {"value": "unknown", "evidence": evidence,
                    "note": "a gtag config sets send_page_view, whose value is not known statically"}
        return {"value": "yes", "evidence": evidence,
                "note": "page_view is sent by the gtag config command by default (Google Analytics, Measure pageviews)"}
    dynamic = sorted([e for e in events if not e.get("name")] +
                     [e for e in inventory.get("dynamic_events") or [] if isinstance(e, dict) and e.get("file")],
                     key=lambda e: (e["file"], e.get("line") or 0))
    if dynamic:
        return {"value": "unknown", "evidence": [f"{e['file']}:{e.get('line')} (name not a literal)" for e in dynamic],
                "note": f"{event} is not a literal event name in the code, but some event names are computed"}
    if inventory.get("gtm_containers"):
        return {"value": "unknown", "evidence": [f"GTM container {c}" for c in inventory["gtm_containers"]],
                "note": f"{event} is not in the code; tags configured in the GTM container are not visible to a code scan"}
    return {"value": "no", "evidence": [], "note": f"{event} is not among the {len(events)} events of the inventory"}


def step_matcher(step: dict):
    """A test of a page location against the step's page or URL pattern; None when the step names neither."""
    if step.get("page"):
        wanted = normalize_page(step["page"])
        return lambda value: normalize_page(value) == wanted
    if step.get("url_pattern"):
        pattern = step["url_pattern"] if step["url_pattern"].startswith("/") else "/" + step["url_pattern"]
        return lambda value: fnmatch.fnmatchcase(normalize_page(value), pattern)
    return None


def page_locations(entry: dict) -> list[str]:
    """The page locations an observed-events entry records (a string or a list of strings); empty when none."""
    value = (entry.get("params") or {}).get("page_location") if isinstance(entry.get("params"), dict) else None
    if nonempty(value):
        return [value]
    if isinstance(value, list):
        return [v for v in value if nonempty(v)]
    return []


def by_page(events: list[dict]) -> list[dict]:
    """Entries with a `pages` breakdown (path and count per page, and `hits_without_page`; references/layers.md)
    split into one entry per page and one for the hits without a page, so each count belongs to one page."""
    split = []
    for e in events:
        pages = e.get("pages")
        if not isinstance(pages, list) or page_locations(e):
            split.append(e)
            continue
        for page in pages:
            if isinstance(page, dict) and nonempty(page.get("path")) and type(page.get("count")) is int and page["count"] > 0:
                split.append({**e, "count": page["count"], "params": {**(e.get("params") or {}), "page_location": page["path"]}})
        rest = e.get("hits_without_page")
        if type(rest) is int and rest > 0:
            split.append({**e, "count": rest})
    return split


def observed(step: dict, events: list[dict] | None, expecting: dict[str, list[str]]) -> dict:
    """The observed value of one step, bound to the step's page when the evidence records page locations.

    `expecting` maps each event name to the funnel steps that expect it: an entry without a page location
    belongs to a step only when no other step expects the same event."""
    if events is None:
        return {"value": UNAVAILABLE, "evidence": [], "note": "no observed-events input"}
    event = step.get("expected_event")
    if not event:
        return {"value": "unknown", "evidence": [], "note": "the step names no expected event"}
    matched = [e for e in by_page(events) if e["name"] == event and e["count"] > 0]
    if not matched:
        return {"value": "no", "evidence": [], "note": f"{event} was not seen in the supplied evidence"}
    matches = step_matcher(step)
    located = [e for e in matched if page_locations(e)]
    unlocated = [e for e in matched if not page_locations(e)]
    on_page = [e for e in located if matches is not None and any(matches(v) for v in page_locations(e))]
    others = sorted(expecting.get(event, []))

    def found(entries: list[dict], note: str) -> dict:
        total = sum(e["count"] for e in entries)
        sources = sorted({str(e.get("source") or "-") for e in entries})
        return {"value": "yes", "count": total, "evidence": [f"observed-events: {event} x{total} in {', '.join(sources)}"],
                "note": note}

    if matches is None:
        return found(matched, "the step names no page: the count is the event's total in the evidence")
    if on_page:
        notes = []
        if any(not all(matches(v) for v in page_locations(e)) for e in on_page):
            notes.append("an entry also lists other pages, so the count may include hits on them")
        if unlocated:
            notes.append(f"{sum(e['count'] for e in unlocated)} more hit(s) of {event} have no page location and are not counted")
        return found(on_page, "; ".join(notes) or "matched by page location")
    if unlocated and len(others) <= 1:
        return found(unlocated, "matched by event name only: the evidence records no page location (event-wide count)")
    if unlocated:
        total = sum(e["count"] for e in unlocated)
        return {"value": "unknown", "evidence": [f"observed-events: {event} x{total} without a page location"],
                "note": f"{event} is expected by the steps {', '.join(others)}; the evidence does not show which page it was sent from"}
    pages = sorted({v for e in located for v in page_locations(e)})
    return {"value": "no", "evidence": [], "note": f"{event} was seen only on other pages: {', '.join(pages)}"}


def reported(step: dict, events: list[dict] | None, rejected: list[dict]) -> dict:
    if events is None:
        return {"value": UNAVAILABLE, "evidence": [], "note": "no report export"}
    event = step.get("expected_event")
    if not event:
        return {"value": "unknown", "evidence": [], "note": "the step names no expected event"}
    bad = [r for r in rejected if r["event"] == event]
    if bad:
        return {"value": "unknown", "evidence": [f"report export: row {r['row']} of {event} has the count {r['value']!r}" for r in bad],
                "note": "a row of this event was rejected, so its total is not known"}
    matched = [e for e in events if e["name"] == event]
    if not matched:
        return {"value": "unknown", "evidence": [], "note": f"{event} is not listed in the export"}
    total = sum(e["count"] for e in matched)
    return {"value": total, "evidence": [f"report export: {event} = {total}"],
            "note": "the export's total for the event, not limited to this step's page"}


def join(funnel: dict, pages: dict | None, inventory: dict | None, observed_data: dict | None,
         reported_data: dict | None, sources: dict[str, str | None]) -> dict:
    steps = check_funnel(funnel)
    page_list = pages["pages"] if pages is not None else None
    inventory_list = inventory["events"] if inventory is not None else None  # for the mismatch checks
    observed_list = observed_data["events"] if observed_data is not None else None
    reported_list = reported_data["events"] if reported_data is not None else None
    rejected = reported_data.get("rejected_rows", []) if reported_data is not None else []
    if all(x is None for x in (page_list, inventory_list, observed_list, reported_list)):
        raise Refused(["no layer has evidence: give at least one of --page-signals, --tracking-inventory, "
                       "--observed-events or --reported"])
    expecting: dict[str, list[str]] = {}
    for step in steps:
        if step.get("expected_event"):
            expecting.setdefault(step["expected_event"], []).append(step["id"])
    rows, mismatches = [], []
    for step in steps:
        row = {"id": step["id"], "page": step.get("page") or step.get("url_pattern"),
               "expected_event": step.get("expected_event"), "conversion": step["conversion"],
               "discoverable": discoverable(step, page_list), "tracked": tracked(step, inventory),
               "observed": observed(step, observed_list, expecting), "reported": reported(step, reported_list, rejected)}
        rows.append(row)
        if row["tracked"]["value"] == "yes" and row["observed"]["value"] == "no":
            mismatches.append({"type": "tracked_not_observed", "step": step["id"], "event": step["expected_event"],
                               "evidence": row["tracked"]["evidence"]})
        if (step["conversion"] and isinstance(row["reported"]["value"], int) and row["reported"]["value"] > 0
                and row["observed"]["value"] == "no"):
            mismatches.append({"type": "reported_without_observed", "step": step["id"], "event": step["expected_event"],
                               "evidence": row["reported"]["evidence"]})
    if observed_list is not None and inventory_list is not None:
        # The same rule as the per-step `tracked` value: a computed name or a GTM container makes it unknown.
        for name in sorted({e["name"] for e in observed_list if e["count"] > 0}):
            if tracked({"expected_event": name}, inventory)["value"] != "no":
                continue
            # Tied to each step whose own observed value shows the event (seen on its page, or by name when
            # only that step expects it): the per-step table's evidence, never the first step of that name.
            seen_on = [row for row in rows if row["expected_event"] == name and row["observed"]["value"] == "yes"]
            for row in seen_on:
                mismatches.append({"type": "observed_not_tracked", "step": row["id"], "event": name,
                                   "evidence": row["observed"]["evidence"]})
            if not seen_on:
                sources_seen = sorted({str(e.get("source") or "-") for e in observed_list if e["name"] == name})
                mismatches.append({"type": "observed_not_tracked", "step": None, "event": name,
                                   "evidence": [f"observed-events: {name} in {', '.join(sources_seen)}"]})
    order = {"tracked_not_observed": 0, "observed_not_tracked": 1, "reported_without_observed": 2}
    step_index = {s["id"]: i for i, s in enumerate(steps)}
    mismatches.sort(key=lambda m: (order[m["type"]], step_index.get(m["step"], len(steps)), m["event"] or ""))
    available = {"discoverability": page_list is not None, "tracking": inventory_list is not None,
                 "observed": observed_list is not None, "reported": reported_list is not None}
    not_checked = []
    if not (available["tracking"] and available["observed"]):
        not_checked += ["tracked_not_observed", "observed_not_tracked"]
    if not (available["reported"] and available["observed"]):
        not_checked.append("reported_without_observed")
    return {"format": JOIN_FORMAT, "format_version": 2,
            "layers": {layer: {"status": "available" if available[layer] else UNAVAILABLE, "source": sources.get(layer)}
                       for layer in LAYERS},
            "steps": rows, "mismatches": mismatches, "mismatches_not_checked": not_checked,
            "reported_rows_rejected": rejected}


def show(value: dict) -> str:
    text = str(value["value"])
    return text.replace("|", "\\|")


def cell(value: object) -> str:
    text = "; ".join(map(str, value)) if isinstance(value, list) else str(value)
    return text.replace("|", "\\|").replace("\n", " ") or "-"


def join_lines(result: dict) -> list[str]:
    lines = ["| Step | Page | Event | Conversion | Discoverable | Tracked in code | Observed | Reported |",
             "|---|---|---|---|---|---|---|---|"]
    for row in result["steps"]:
        lines.append("| " + " | ".join([row["id"], row["page"] or "-", row["expected_event"] or "-",
                                         "yes" if row["conversion"] else "no", show(row["discoverable"]),
                                         show(row["tracked"]), show(row["observed"]), show(row["reported"])]) + " |")
    notes = [f"- {row['id']} {layer}: {cell(row[key]['note'])}" for row in result["steps"]
             for layer, key in (("discoverable", "discoverable"), ("tracked", "tracked"), ("observed", "observed"),
                                ("reported", "reported"))
             if row[key].get("note") and row[key]["value"] != UNAVAILABLE]
    if notes:
        lines += ["", "Notes:"] + notes
    lines += ["", "### Mismatches", ""]
    if result["mismatches"]:
        lines += [f"- {m['type']}: step {m['step'] or '-'}, event {m['event']} ({'; '.join(m['evidence']) or '-'})"
                  for m in result["mismatches"]]
    else:
        lines.append("None found between the available layers.")
    if result["mismatches_not_checked"]:
        lines.append(f"- Not checked ({UNAVAILABLE} layer): {', '.join(result['mismatches_not_checked'])}")
    if result.get("reported_rows_rejected"):
        lines += ["", "### Rejected export rows", ""]
        lines += [f"- row {r['row']} ({r['event']}): count {r['value']!r}: {r['reason']}" for r in result["reported_rows_rejected"]]
    lines += ["", "### Layers", ""]
    lines += [f"- {layer}: {info['status']}{'' if not info['source'] else ' (' + info['source'] + ')'}"
              for layer, info in result["layers"].items()]
    return lines


def render_markdown(result: dict) -> str:
    return "\n".join(["## Visibility by funnel step", ""] + join_lines(result)) + "\n"


def finding_lines(findings: list[dict]) -> list[str]:
    lines = []
    for f in findings:
        summary = next((f[k] for k in ("summary", "title", "issue", "recommendation") if nonempty(f.get(k))), "")
        lines.append(f"- {f['id']}" + (f": {cell(summary)}" if summary else ""))
    return lines or ["None."]


def unavailable_lines(gaps: list[dict]) -> list[str]:
    lines = []
    for gap in gaps:
        if gap["result"] == UNAVAILABLE:
            lines += [f"GAP: the {gap['layer']} layer", f"- Checked: {cell(gap['reason'])}", f"- Result: {UNAVAILABLE}",
                      f"- Would establish: {WOULD_ESTABLISH[gap['layer']]}", ""]
    return lines


def render_final(final: dict) -> str:
    if final["outcome"] == "stopped":
        # The stop form of an answer (output conventions, decision D1): the stop line, then only gap records.
        lines = ["INSUFFICIENT_EVIDENCE: no layer of the funnel has evidence", ""] + unavailable_lines(final["evidence_gaps"])
        return "\n".join(lines).rstrip("\n") + "\n"
    lines = ["## Search and conversion visibility result", "", f"Funnel: {final['funnel_file']}", ""]
    lines += join_lines(final)
    lines += ["", "### SEO findings (discoverability)", ""] + finding_lines(final["seo_findings"])
    lines += ["", "### Tracking findings", ""] + finding_lines(final["tracking_findings"])
    lines += ["", "### Evidence gaps", ""]
    lines += unavailable_lines(final["evidence_gaps"]) or ["None."]
    return "\n".join(lines).rstrip("\n") + "\n"


def load_object(path: Path) -> dict:
    value = common.read_json(path)
    if not isinstance(value, dict):
        raise common.InvalidJSON(f"{path}: not a JSON object")
    return value


# ---------------------------------------------------------------- handoffs

def existing_file(value: object) -> bool:
    return nonempty(value) and Path(value).is_absolute() and Path(value).is_file()


def check_define_funnel(handoff: dict) -> list[str]:
    errors = []
    if not existing_file(handoff.get("funnel_file")):
        errors.append("`funnel_file` must be the absolute path of the funnel definition")
    else:
        try:
            check_funnel(common.read_json(Path(handoff["funnel_file"])))
        except Refused as exc:
            errors += exc.errors
        except (OSError, common.InvalidJSON) as exc:
            errors.append(f"funnel: {exc}")
    layers = handoff.get("layers")
    if not isinstance(layers, dict) or sorted(layers) != sorted(LAYERS):
        return errors + [f"`layers` must name each of {', '.join(LAYERS)} once, with its `evidence` or the reason it is `unavailable`"]
    for layer in LAYERS:
        entry = layers[layer]
        if not isinstance(entry, dict) or len(entry) != 1 or not (nonempty(entry.get("evidence")) or nonempty(entry.get("unavailable"))):
            errors.append(f"layer {layer}: give either {{\"evidence\": \"<what was supplied>\"}} or "
                          "{\"unavailable\": \"<why there is none>\"}")
    return errors


def check_handoff(step: str, handoff: dict, report: Path | None) -> tuple[list[str], list[Path]]:
    """Every problem of one step's handoff, and the files it names (all read by the join)."""
    if step == "define-funnel":
        errors = check_define_funnel(handoff)
        return errors, ([Path(handoff["funnel_file"])] if not errors else [])
    layer = STEP_LAYER[step]
    _, field, kind, needs_report = LAYER_STEPS[layer]
    errors, files = [], []
    if kind is not None and handoff.get("extracted_by", "script") not in EXTRACTED_BY:
        errors.append(f"`extracted_by` must be {' or '.join(repr(v) for v in EXTRACTED_BY)}: `hand` when the "
                      "specialist has no script and the data file was written from the inspected material")
    if needs_report:
        named = handoff.get("report_file")
        if not existing_file(named):
            errors.append("`report_file` must be the absolute path of the specialist's report")
        elif report is not None and not common.same_file(Path(named), report):
            errors.append(f"`report_file` must name the specialist report given with --report ({report})")
        elif not Path(named).read_text(encoding="utf-8", errors="replace").strip():
            errors.append(f"the specialist report {Path(named).name} is empty; a handoff comes from the specialist's "
                          "saved report: run the specialist again and save its report unchanged")
        else:
            files.append(Path(named))
        findings = handoff.get("findings")
        if not isinstance(findings, list) or any(not isinstance(f, dict) or not nonempty(f.get("id")) for f in findings):
            errors.append("`findings` must be a list of objects, each with an `id`")
        elif len({f["id"] for f in findings}) != len(findings):
            errors.append("`findings`: every finding needs its own `id`")
        elif files:
            texts = [v for f in findings for v in f.values() if isinstance(v, str)]
            report_text = files[0].read_text(encoding="utf-8", errors="replace")
            errors += [f"{shown} is not cited in the specialist report {files[0].name}; a finding comes from the "
                       "report: copy its locator, or run the specialist again"
                       for shown in common.locators_not_in_report(common.locators_in(texts), report_text)]
    if step == "observed-events":
        sources = handoff.get("sources")
        if not isinstance(sources, list) or not sources or any(not existing_file(s) for s in sources):
            errors.append("`sources` must list the absolute paths of the collection evidence the events were "
                          "extracted from (HAR, DebugView export, network log)")
        else:
            files += [Path(s) for s in sources]
    if step == "reported-conversions":
        if not nonempty(handoff.get("period")):
            errors.append("`period` must state the period of the export")
        for column in ("name_column", "count_column"):
            if column in handoff and not nonempty(handoff[column]):
                errors.append(f"`{column}` must be a column name of the export")
    data_file = handoff.get(field)
    if not existing_file(data_file):
        errors.append(f"`{field}` must be the absolute path of an existing "
                      f"{FORMATS[kind][0] if kind else 'GA4 report export (CSV or JSON)'} file")
        return errors, files
    try:
        if kind is None:
            data = read_reported(Path(data_file), handoff.get("name_column") or "Event name", handoff.get("count_column") or "Event count")
            conflict = period_conflict(handoff.get("period"), data["export_period"]) if nonempty(handoff.get("period")) else None
            if conflict:
                errors.append(conflict)
        else:
            check_format(common.read_json(Path(data_file)), kind)
        files.append(Path(data_file))
    except Refused as exc:
        errors += exc.errors
    except (OSError, UnicodeDecodeError, common.InvalidJSON) as exc:
        errors.append(str(exc))
    return errors, files


ASSEMBLE_STEPS = ("discoverability", "tracking-implementation", "observed-events", "reported-conversions")


def build_final(define_path: Path, handoff_paths: dict[str, Path | None]) -> tuple[dict, list[tuple[str, Path]]]:
    define = load_object(define_path)
    errors, files = check_handoff("define-funnel", define, None)
    if errors:
        raise Refused([f"define-funnel: {e}" for e in errors])
    read: list[tuple[str, Path]] = [("define-funnel", define_path), ("funnel", files[0])]
    handoffs: dict[str, dict] = {}
    for step in ASSEMBLE_STEPS:
        layer = STEP_LAYER[step]
        planned = define["layers"][layer]
        path = handoff_paths.get(step)
        if path is None:
            if "evidence" in planned:
                errors.append(f"layer {layer}: define-funnel lists its evidence ({planned['evidence']}), but no "
                              f"{step} handoff was given; run that step, or mark the layer unavailable with the reason")
            continue
        if "unavailable" in planned:
            errors.append(f"layer {layer}: define-funnel marks it unavailable ({planned['unavailable']}), but a {step} "
                          "handoff was given; correct define-funnel to list the evidence, or leave the handoff out")
            continue
        handoff = load_object(path)
        problems, named = check_handoff(step, handoff, None)
        errors += [f"{step}: {p}" for p in problems]
        handoffs[step] = handoff
        read += [(step, path)] + [(f"{step} file", n) for n in named]
    if errors:
        raise Refused(errors)
    gaps = [{"layer": layer, "result": UNAVAILABLE, "reason": define["layers"][layer]["unavailable"]}
            for layer in LAYERS if "unavailable" in define["layers"][layer]]
    if not handoffs:
        # No layer has evidence: the result is the stop, with one gap record per layer.
        final = {"format": RESULT_FORMAT, "format_version": 1, "outcome": "stopped",
                 "funnel_file": str(Path(define["funnel_file"]).resolve()), "evidence_gaps": gaps,
                 "inputs": inputs_record(read)}
        return final, read
    data_file = {step: Path(h[LAYER_STEPS[STEP_LAYER[step]][1]]) for step, h in handoffs.items()}
    pages = check_format(common.read_json(data_file["discoverability"]), "page-signals") if "discoverability" in data_file else None
    inventory = check_format(common.read_json(data_file["tracking-implementation"]), "tracking-inventory") \
        if "tracking-implementation" in data_file else None
    observed_data = check_format(common.read_json(data_file["observed-events"]), "observed-events") \
        if "observed-events" in data_file else None
    reported_data = None
    if "reported-conversions" in handoffs:
        h = handoffs["reported-conversions"]
        reported_data = read_reported(data_file["reported-conversions"], h.get("name_column") or "Event name",
                                      h.get("count_column") or "Event count")
    sources = {STEP_LAYER[step]: path.name + (", written by hand" if handoffs[step].get("extracted_by") == "hand" else "")
               for step, path in data_file.items()}
    joined = join(common.read_json(Path(define["funnel_file"])), pages, inventory, observed_data, reported_data, sources)
    gaps += [{"layer": "reported", "result": "rejected row", **row} for row in joined["reported_rows_rejected"]]
    final = {"format": RESULT_FORMAT, "format_version": 1, "outcome": "complete",
             "funnel_file": str(Path(define["funnel_file"]).resolve()),
             "period": handoffs["reported-conversions"]["period"] if "reported-conversions" in handoffs else None,
             **{k: joined[k] for k in ("layers", "steps", "mismatches", "mismatches_not_checked", "reported_rows_rejected")},
             "seo_findings": handoffs.get("discoverability", {}).get("findings", []),
             "tracking_findings": handoffs.get("tracking-implementation", {}).get("findings", []),
             "evidence_gaps": gaps, "inputs": inputs_record(read)}
    return final, read


def inputs_record(read: list[tuple[str, Path]]) -> list[dict]:
    seen, records = set(), []
    for role, path in read:
        resolved = Path(path).resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        records.append({"role": role, "path": str(resolved), "sha256": common.sha256_file(resolved)})
    return records


# ---------------------------------------------------------------- outputs

def guard_outputs(outputs: list[tuple[str, Path]], protected: list[Path]) -> None:
    """Usage error (exit 2) before anything is written: an output is a folder, an input or the other output."""
    for option, path in outputs:
        if path.is_dir():
            common.fail_usage(f"{option} {path} is a folder; give a file path")
        others = [p for o, p in outputs if o != option]
        common.guard_output(path, list(protected) + others, option)


def write_atomic(path: Path, text: str) -> None:
    """Replace `path` with `text` through a new temporary file in the same folder, never through a symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# The first line of each form of the Markdown result, to find a second result in a delivered answer.
RESULT_HEADS = ("## Search and conversion visibility result", "INSUFFICIENT_EVIDENCE: no layer of the funnel has evidence",)


def stale_reasons(outputs: list[tuple[Path, str]], inputs: list[dict], answer: Path | None = None) -> list[str]:
    """Why the files at the output paths are not the result computed now, or the answer does not contain
    the Markdown result unchanged; empty when both hold."""
    reasons = []
    if answer is not None:
        if not answer.is_file():
            reasons.append(f"--answer {answer} is not a file")
        else:
            delivered = answer.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            if outputs[1][1] not in delivered:
                reasons.append(f"the answer {answer} does not contain the result computed from the current inputs, unchanged; "
                               "copy the Markdown result into it with a shell command")
            # An earlier result left in the answer beside the current one: both would be delivered.
            if sum(line.startswith(RESULT_HEADS) for line in delivered.split("\n")) > 1:
                reasons.append(f"the answer {answer} contains more than one result; write it again from the current "
                               "Markdown result, as a new file")
    for path, text in outputs:
        if not path.is_file():
            reasons.append(f"stale: {path} does not exist")
        elif path.read_bytes() != text.encode("utf-8"):
            reasons.append(f"stale: {path} differs from the result computed from the current inputs")
    if reasons:
        try:
            old = {e["path"]: e for e in load_object(outputs[0][0]).get("inputs") or [] if isinstance(e, dict)}
        except (OSError, common.InvalidJSON):
            old = {}
        new = {e["path"]: e for e in inputs}
        reasons += [f"stale: input {e['role']} {p} changed since the result was written"
                    for p, e in new.items() if p in old and old[p].get("sha256") != e["sha256"]]
        reasons += [f"stale: input {e['role']} {p} was not an input of the delivered result" for p, e in new.items() if p not in old]
        reasons += [f"stale: the delivered result was computed from {p}, which is no longer an input" for p in old if p not in new]
    return reasons


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    j = sub.add_parser("join")
    j.add_argument("--funnel", type=Path, required=True)
    j.add_argument("--page-signals", type=Path)
    j.add_argument("--tracking-inventory", type=Path)
    j.add_argument("--observed-events", type=Path)
    j.add_argument("--reported", type=Path)
    j.add_argument("--name-column", default="Event name")
    j.add_argument("--count-column", default="Event count")
    h = sub.add_parser("handoff")
    h.add_argument("--step", choices=("define-funnel", *ASSEMBLE_STEPS), required=True)
    h.add_argument("--handoff", type=Path, required=True)
    h.add_argument("--report", type=Path)
    a = sub.add_parser("assemble")
    a.add_argument("--define-funnel", type=Path, required=True)
    for step in ASSEMBLE_STEPS:
        a.add_argument(f"--{step}", type=Path, dest=step.replace("-", "_"))
    a.add_argument("--verify", action="store_true")
    a.add_argument("--answer", type=Path)
    for each in (j, a):
        each.add_argument("--out-json", type=Path, required=True)
        each.add_argument("--out-md", type=Path, required=True)
    for each in (j, h, a):
        each.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if getattr(args, "answer", None) is not None and not args.verify:
        common.fail_usage("--answer goes with --verify: the check that the delivered answer contains the result unchanged")
    outputs = [("--out-json", args.out_json), ("--out-md", args.out_md)] if args.command != "handoff" else []
    if args.command == "join":
        explicit = [p for p in (args.funnel, args.page_signals, args.tracking_inventory, args.observed_events, args.reported) if p]
    elif args.command == "assemble":
        explicit = [args.define_funnel] + [getattr(args, s.replace("-", "_")) for s in ASSEMBLE_STEPS
                                           if getattr(args, s.replace("-", "_"))]
    if outputs and not getattr(args, "verify", False):
        guard_outputs(outputs, explicit)  # before anything is read or written
    try:
        if args.command == "handoff":
            if args.step in ("discoverability", "tracking-implementation") and args.report is None:
                common.fail_usage(f"--report is required for step {args.step}: the specialist report the handoff names")
            errors, _ = check_handoff(args.step, load_object(args.handoff), args.report)
            common.report({"check": "visibility_handoff", "subject": str(args.handoff), "result": "fail" if errors else "pass",
                           "errors": errors, "warnings": []}, args.json)
            return common.EXIT_FAIL if errors else common.EXIT_PASS
        if args.command == "join":
            check, read = "visibility_join", explicit
            data = {
                "pages": check_format(common.read_json(args.page_signals), "page-signals") if args.page_signals else None,
                "inventory": check_format(common.read_json(args.tracking_inventory), "tracking-inventory") if args.tracking_inventory else None,
                "observed": check_format(common.read_json(args.observed_events), "observed-events") if args.observed_events else None,
                "reported": read_reported(args.reported, args.name_column, args.count_column) if args.reported else None,
            }
            sources = {"discoverability": args.page_signals, "tracking": args.tracking_inventory,
                       "observed": args.observed_events, "reported": args.reported}
            result = join(load_object(args.funnel), data["pages"], data["inventory"], data["observed"], data["reported"],
                          {k: (v.name if v else None) for k, v in sources.items()})
            texts = [(args.out_json, dump(result)), (args.out_md, render_markdown(result))]
        else:
            check = "visibility_assemble"
            paths = {step: getattr(args, step.replace("-", "_")) for step in ASSEMBLE_STEPS}
            final, pairs = build_final(args.define_funnel, paths)
            read = [path for _, path in pairs]
            texts = [(args.out_json, dump(final)), (args.out_md, render_final(final))]
    except Refused as exc:
        common.report({"check": "visibility_" + args.command, "subject": str(args.out_json), "result": "fail",
                       "errors": exc.errors, "warnings": []}, args.json)
        return common.EXIT_FAIL
    except (OSError, UnicodeDecodeError, common.InvalidJSON) as exc:
        common.report({"check": "join_visibility_layers", "result": "unavailable",
                       "errors": [f"the check did not run: {exc}"]}, False)
        return common.EXIT_UNAVAILABLE
    if getattr(args, "verify", False):
        reasons = stale_reasons(texts, final["inputs"], args.answer)
        common.report({"check": "visibility_verify", "subject": str(args.out_json), "result": "fail" if reasons else "pass",
                       "errors": reasons, "warnings": []}, args.json)
        return common.EXIT_FAIL if reasons else common.EXIT_PASS
    guard_outputs(outputs, read)
    for path, text in texts:
        write_atomic(path, text)
    common.report({"check": check, "subject": str(args.out_json), "result": "pass", "errors": [], "warnings": []}, args.json)
    return common.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
