"""Detect days of Find a Tender data missing from the sibling corpus govbuy is built on.

govbuy rebuilds its award, opportunity and pipeline tables from uk_tenders_public, so a hole there
becomes a hole here while every freshness check stays green (uk-tenders-mcp issue 230). Bank
holidays also look quiet, so each suspect weekday is confirmed against Find a Tender itself."""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from statistics import median, quantiles
import httpx
from google.cloud import bigquery
from . import bq, config

LOOKBACK_DAYS = 730
QUIET_FRACTION = 0.2
BASELINE_DAYS = 60  # volumes grow over time, so compare each day with its neighbours
FTS = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"


def suspect_days(counts: dict[date, int], start: date, end: date) -> list[date]:
    """Weekdays in [start, end) holding under QUIET_FRACTION of the local weekday median."""
    days = [start + timedelta(days=i) for i in range((end - start).days)]
    weekdays = [d for d in days if d.weekday() < 5]
    held = [d for d in weekdays if counts.get(d)]
    if not held:
        return weekdays
    # Upper quartile: a hole covering most of the span must not become the baseline.
    volumes = [counts[d] for d in held]
    overall = quantiles(volumes, n=4)[2] if len(volumes) > 1 else volumes[0]
    out = []
    for d in weekdays:
        near = [counts[h] for h in held if abs((h - d).days) <= BASELINE_DAYS]
        # Inside a long hole the neighbours are only stragglers, so fall back to the whole corpus.
        base = max(median(near), overall / 2) if near else overall
        if counts.get(d, 0) < QUIET_FRACTION * base:
            out.append(d)
    return out


def published_upstream(day: date) -> set[str]:
    """OCIDs Find a Tender released on the day, from its first page of 100."""
    r = httpx.get(FTS, timeout=60, headers={"User-Agent": config.USER_AGENT}, params={
        "limit": 100, "updatedFrom": f"{day}T00:00:00", "updatedTo": f"{day + timedelta(days=1)}T00:00:00"})
    r.raise_for_status()
    return {rel["ocid"] for rel in r.json().get("releases") or [] if rel.get("ocid")}


def held_ocids(ocids: set[str]) -> int:
    """How many of these processes the corpus holds, whatever date they now carry."""
    job = bq.client().query(
        f"SELECT COUNT(DISTINCT ocid) n FROM `{config.PROJECT}.{config.SIBLING_DATASET}.compiled_process` WHERE ocid IN UNNEST(@o)",
        job_config=bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("o", "STRING", sorted(ocids))]))
    return next(iter(job.result()))["n"]


def is_gap(upstream: set[str], held=held_ocids) -> bool:
    """True when most of a day's processes are absent. Daily counts cannot show this: they use each
    process's latest update, so a complete day shrinks as its processes are updated."""
    return len(upstream) >= 10 and held(upstream) < len(upstream) / 2


def check(upstream=published_upstream, max_confirm: int = 40) -> int:
    rows = bq.query(
        f"SELECT DATE(last_updated) d, COUNT(*) n FROM `{config.PROJECT}.{config.SIBLING_DATASET}.compiled_process` "
        f"WHERE source='fts' AND DATE(last_updated) >= DATE_SUB(CURRENT_DATE(), INTERVAL {LOOKBACK_DAYS} DAY) GROUP BY d")
    counts = {r["d"]: r["n"] for r in rows}
    today = datetime.now(timezone.utc).date()
    suspects = suspect_days(counts, today - timedelta(days=LOOKBACK_DAYS), today)
    if len(suspects) > max_confirm:
        print(f"SIBLING GAP ALERT: {len(suspects)} weekdays of Find a Tender data look missing, {suspects[0]} to {suspects[-1]}.")
        return 2
    gaps = [d for d in suspects if is_gap(upstream(d))]
    if gaps:
        print(f"SIBLING GAP ALERT: Find a Tender days missing from the sibling corpus: {', '.join(map(str, gaps))}.")
        return 2
    print(f"OK: no missing Find a Tender days ({len(suspects)} quiet days match the source).")
    return 0
