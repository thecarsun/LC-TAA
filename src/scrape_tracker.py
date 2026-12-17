# LC-TAA v8.4.1 - source outcome classification alignment (2026-12-16)
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import time
from collections import Counter
from datetime import date, datetime
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, parse_qs
from contextlib import contextmanager
from uuid import uuid4

URL = "https://www.justsecurity.org/wp-content/uploads/js-tracker/index.json"
BASE = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = BASE / "data" / "processed"
LEGACY_CSV_COLS = [
    "case_name", "case_url", "filings", "filed_date", "state_ags",
    "case_status", "issue_area", "executive_action", "last_case_update",
]

CASES_CSV_COLS = LEGACY_CSV_COLS + ["outcome_group"]

OUTCOME_GROUPS = ("plaintiff", "government", "neutral")

FILES = ("cases.csv", "filters.json", "last_run.txt")
TOPIC_ALIASES = {
    "Governance and Defunding Global Media and Global Internet Freedom (Executive Order 14217 - Commencing the Reduction of the Federal Bureaucracy) (Executive Order 14238 - Continuing the Reduction of…":
        "Governance and Defunding Global Media and Global Internet Freedom (Executive Order 14217 - Commencing the Reduction of the Federal Bureaucracy) (Executive Order 14238 - Continuing the Reduction of the Federal Bureaucracy) (Executive Order 14290 - Ending Taxpayer Subsidization of Biased Media)",
    "Habeas Corpus and Removal of Protestors (Protecting the United States from Foreign Terrorists and Other National Security and Public Safety Threats Executive Order 14161) (Additional Measures to…":
        "Habeas Corpus and Removal of Protestors (Protecting the United States from Foreign Terrorists and Other National Security and Public Safety Threats Executive Order 14161) (Additional Measures to Combat Anti-Semitism (Executive Order 14188))",
    "Unleashing American Energy (Executive Order No. 14154); Ending Radical and Wasteful Government DEI Programs and Preferencing (Executive Order 14151); Implementing the President’s “Department of…":
        "Unleashing American Energy (Executive Order No. 14154); Ending Radical and Wasteful Government DEI Programs and Preferencing (Executive Order 14151); Implementing the President’s “Department of Government Efficiency” Cost Efficiency Initiative (Executive Order 14222)",
}
# Insertion order defines canonical ordering for equivalent combinations.
STATE_AG_LABELS = {
    "State A.G. Plaintiffs": "State A.G. Plaintiffs",
    "State Amicus Brief for Plaintiffs": "Plaintiff-side\u00a0State\u00a0Amicus",
    "State Amicus Brief for Defendants": "Defendant-side\u00a0State\u00a0Amicus",
    "State-Intervenor Plaintiff": "State-intervenor-Plaintiff",
    "State-Intervenor Defendant": "State-intervenor-Defendant",
}


def fetch_source():
    for attempt in range(1, 4):
        try:
            request = Request(URL, headers={"User-Agent": "LC-TAA/8.4.1", "Accept": "application/json"})
            with urlopen(request, timeout=60) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                return json.load(response)
        except Exception as exc:
            print(f"Fetch attempt {attempt}/3 failed: {exc}", flush=True)
            if attempt == 3:
                raise
            time.sleep(3 * attempt)


def require_text(record, key, *, optional=False):
    value = record[key]
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ValueError(f"Invalid text field: {key}")
    return value.strip()


def require_list(record, key):
    value = record[key]
    if not isinstance(value, list):
        raise ValueError(f"Expected list: {key}")
    return value


def iso_date(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Not an ISO calendar date: {value!r}")
    return value


def validate_source(data):
    if not isinstance(data, dict):
        raise ValueError("Source root is not an object")
    cases = require_list(data, "cases")
    total = data["totals"]["total"]
    if type(total) is not int or total <= 0 or len(cases) != total:
        raise ValueError(f"Source count mismatch: received {len(cases)}, expected {total}")
    ids = [c["id"] for c in cases]
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != total:
        raise ValueError("Invalid or duplicate source case IDs")
    return cases

def validate_outcome_groups(rows, totals):
    expected = totals["groups"]

    if not isinstance(expected, dict):
        raise ValueError("Invalid source outcome totals")

    if set(expected) != set(OUTCOME_GROUPS):
        raise ValueError("Unexpected source outcome classifications")

    if any(type(n) is not int or n < 0 for n in expected.values()):
        raise ValueError("Invalid source outcome counts")

    counts = Counter(row["outcome_group"] for row in rows)

    if set(counts) - set(OUTCOME_GROUPS):
        raise ValueError("Unknown outcome classifications in output")

    actual = {
        group: counts[group]
        for group in OUTCOME_GROUPS
    }

    if sum(expected.values()) != len(rows) or actual != expected:
        raise ValueError(
            f"Outcome reconciliation failed: "
            f"expected={expected}, actual={actual}"
        )

    print("Outcome group reconciliation: PASS")

    for group, count in actual.items():
        print(f"  {group}: {count}")

    return actual

def clean_case_url(value):
    """Canonicalize recognized CourtListener docket URLs, not arbitrary links."""
    original = value.strip()
    if not original:
        return ""
    candidate = unescape(original)
    try:
        parts = urlsplit(candidate)
        if (parts.scheme in ("http", "https") and
                parts.netloc.lower() in ("google.com", "www.google.com") and
                parts.path == "/url"):
            destinations = parse_qs(parts.query).get("q", [])
            if len(destinations) != 1:
                return original
            parts = urlsplit(destinations[0])
        if (parts.scheme not in ("http", "https") or
                parts.netloc.lower() not in ("courtlistener.com", "www.courtlistener.com")):
            return original
        # Match only docket paths. The migrated source sometimes appends
        # HTML-encoded Google tracking parameters after the trailing slash.
        match = re.fullmatch(r"/docket/(\d+)(?:/([a-zA-Z0-9_-]+))?/?(?:&.*)?", parts.path)
        if not match:
            return original
        docket_id, slug = match.groups()
        return f"https://www.courtlistener.com/docket/{docket_id}/" + (f"{slug}/" if slug else "")
    except ValueError:
        return original


def transform_case(case):
    name = require_text(case, "name")
    court = require_text(case, "court", optional=True)
    dockets = require_list(case, "dockets")
    for docket in dockets:
        for key in ("number", "url", "role"):
            require_text(docket, key, optional=True)
    primary = [d for d in dockets if d["role"] == "primary"]
    # Keep primary docket identity; fall back only if no primary is marked.
    chosen = (primary or dockets)[:1]
    docket = chosen[0] if chosen else {}
    display_name = name + (f" ({court})" if court else "")
    if docket.get("number"):
        display_name += "\n\n" + docket["number"].strip()
    filings = []
    for filing in require_list(case, "filings"):
        filings.append(require_text(filing, "label"))
        filed = require_text(filing, "date", optional=True)
        if filed:
            filings.append(iso_date(filed))
    ag = require_list(case, "state_ag")
    unknown = set(ag) - STATE_AG_LABELS.keys()
    if unknown:
        raise ValueError(f"Unknown State AG classifications: {unknown}")
    outcome_group = require_text( case, "group")
    if outcome_group not in OUTCOME_GROUPS:
        raise ValueError(f"Unknown outcome group: {outcome_group!r}")
    topic = require_text(case, "topic")
    if topic.endswith(("…", "...")) and topic not in TOPIC_ALIASES:
        print(f"WARNING: unmapped truncated topic: {topic}")
    return {
        "case_name": display_name,
        "case_url": clean_case_url(docket.get("url", "")),
        "filings": "\n\n".join(filings),
        "filed_date": iso_date(require_text(case, "filed")),
        "state_ags": ", ".join(label for key, label in STATE_AG_LABELS.items() if key in ag),
        "case_status": require_text(case, "status"),
        "issue_area": require_text(case, "issue"),
        "executive_action": TOPIC_ALIASES.get(topic, topic),
        "last_case_update": iso_date(require_text(case, "last")),
        "outcome_group": outcome_group,
    }


def read_baseline(path, *, allow_legacy=False):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        valid_schemas = [CASES_CSV_COLS]

        if allow_legacy:
            valid_schemas.append(LEGACY_CSV_COLS)

        if reader.fieldnames not in valid_schemas:
            raise ValueError(f"Unexpected baseline schema: {path}")
        return list(reader)


def normalized_url(value):
    cleaned = clean_case_url(value)
    # CourtListener docket IDs are the identity, even if the slug changes.
    match = re.fullmatch(r"https://www\.courtlistener\.com/docket/(\d+)/(?:[a-zA-Z0-9_-]+/)?", cleaned)
    return f"courtlistener:docket:{match.group(1)}" if match else cleaned.rstrip("/")


def regression_report(old, source, rows):
    if not old:
        return
    # Match on any source docket URL, only when it identifies one record.
    by_url = {}
    for raw, row in zip(source, rows):
        for url in {normalized_url(d["url"]) for d in raw["dockets"] if d["url"]}:
            by_url.setdefault(url, []).append(row)
    old_counts = Counter(normalized_url(r["case_url"]) for r in old)
    changes = Counter()
    matched = 0
    unmatched = []
    # If different old URLs resolve to one new record, do not count either
    # as a confirmed match. Keep the ambiguity visible for manual review.
    target_counts = Counter(
        id(by_url[key][0]) for prev in old
        if (key := normalized_url(prev["case_url"]))
        and old_counts[key] == 1 and len(by_url.get(key, [])) == 1
    )
    topic_changes = []
    ag_changes = []
    for prev in old:
        url = normalized_url(prev["case_url"])
        candidates = by_url.get(url, [])
        if (not url or old_counts[url] != 1 or len(candidates) != 1
                or target_counts[id(candidates[0])] != 1):
            unmatched.append(" ".join(prev["case_name"].split()))
            continue
        matched += 1
        current = candidates[0]
        for col in CASES_CSV_COLS:
            if col in prev and prev[col] != current[col]:
                changes[col] += 1
        if prev["executive_action"] != current["executive_action"]:
            topic_changes.append((prev["case_name"], prev["executive_action"], current["executive_action"]))
        def ag_set(text):
            return {" ".join(v.split()) for v in text.split(",") if v.strip()}
        if ag_set(prev["state_ags"]) != ag_set(current["state_ags"]):
            ag_changes.append((prev["case_name"], prev["state_ags"], current["state_ags"]))
    print(f"Baseline comparison: {len(old)} old / {len(rows)} new; matched={matched}; unmatched={len(unmatched)}")
    print("Changed fields (matched records):", dict(changes))
    print(f"State AG substantive changes (ignoring order/whitespace): {len(ag_changes)}")
    for name in unmatched:
        print("  Unmatched:", name)
    for name, before, after in topic_changes:
        print(f"  Topic change: {name!r}: {before!r} -> {after!r}")
    for name, before, after in ag_changes[:10]:
        print(f"  State AG change: {name!r}: {before!r} -> {after!r}")


@contextmanager
def staging_directory(output):
    """Create a unique staging directory with appropriate permissions."""
    stage = output / f".lctaa-{uuid4().hex}"

    # On Windows, inherit the parent directory's normal ACL.
    # On other platforms, retain restrictive directory permissions.
    mode = 0o777 if os.name == "nt" else 0o700
    stage.mkdir(mode=mode)

    try:
        yield stage
    finally:
        shutil.rmtree(stage)

def write_outputs(rows, output):
    output.mkdir(parents=True, exist_ok=True)
    with staging_directory(output) as stage:
        with (stage / "cases.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CASES_CSV_COLS)
            writer.writeheader()
            writer.writerows(rows)
        filters = {
            label: sorted({r[key] for r in rows if r[key]})
            for label, key in (("State AGs", "state_ags"), ("Case Status", "case_status"),
                               ("Issue", "issue_area"), ("Executive Action", "executive_action"))
        }
        (stage / "filters.json").write_text(json.dumps(filters, ensure_ascii=False, indent=2), encoding="utf-8")
        (stage / "last_run.txt").write_text(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        if read_baseline(stage / "cases.csv") != rows:
            raise RuntimeError("CSV round-trip validation failed")
        if json.loads((stage / "filters.json").read_text(encoding="utf-8")) != filters:
            raise RuntimeError("Filter round-trip validation failed")
        # Stage all files, back up existing files, replace timestamp last.
        # Individual replaces are atomic; the group is not a crash-proof transaction.
        backups = stage / "backup"
        backups.mkdir()
        for name in FILES:
            if (output / name).exists():
                shutil.copy2(output / name, backups / name)
        replaced = []
        try:
            for name in FILES:
                os.replace(stage / name, output / name)
                replaced.append(name)
        except Exception:
            for name in reversed(replaced):
                if (backups / name).exists():
                    shutil.copy2(backups / name, output / name)
                else:
                    (output / name).unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description="LC-TAA v8.4.1 JSON ingestion")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--baseline", type=Path, help="Existing cases.csv for regression checks")
    parser.add_argument("--allow-count-decrease", action="store_true", help="Allow a reviewed source count decrease")
    args = parser.parse_args()
    baseline = args.baseline or (args.output_dir / "cases.csv")
    old = (
        read_baseline(baseline, allow_legacy = True)
        if baseline.exists() or args.baseline
        else []
    )
    data = fetch_source()
    source = validate_source(data)
    if len(source) < len(old) and not args.allow_count_decrease:
        raise RuntimeError(f"Source count decreased from {len(old)} to {len(source)}; review before publishing")
    print(f"Source version: {data.get('version')}; updated: {data.get('updated_at')}")
    rows = []
    for case in source:
        try:
            rows.append(transform_case(case))
        except Exception as exc:
            raise ValueError(f"Case ID {case['id']}: {exc}") from exc
    validate_outcome_groups(rows, data["totals"])
    print(f"Validated cases: {len(rows)}; unique IDs: {len(source)}")
    for col in CASES_CSV_COLS:
        print(f"  {col}: {sum(bool(r[col]) for r in rows)}/{len(rows)} populated")
    print("Issue areas:", len({r['issue_area'] for r in rows}))
    print("Executive action classifications:", len({r['executive_action'] for r in rows}))
    regression_report(old, source, rows)
    write_outputs(rows, args.output_dir)
    print(f"SUCCESS: wrote {len(rows)} cases to {args.output_dir}")


if __name__ == "__main__":
    main()
