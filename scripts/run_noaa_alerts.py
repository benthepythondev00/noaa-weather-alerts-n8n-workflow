#!/usr/bin/env python3
"""Run the NOAA Weather Alerts Intelligence Apify Actor and save normalized alert rows plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~noaa-weather-alerts-intelligence/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/noaa-weather-alerts-intelligence"
SEVERITIES = ("Extreme", "Severe", "Moderate", "Minor")
URGENCIES = ("Immediate", "Expected", "Future")
CERTAINTIES = ("Observed", "Likely", "Possible", "Unlikely")
STATUSES = ("actual", "exercise", "test")
MESSAGE_TYPES = ("alert", "update", "cancel")
REGIONS = ("AL", "AT", "GL", "GM", "PA", "PI")
ESCALATION_DELTA = 5
MAX_LIST_ITEMS = 10
MAX_ITEM_LENGTH = 100
CSV_FIELDS = (
    "alert_key",
    "alert_id",
    "event",
    "headline",
    "severity",
    "urgency",
    "certainty",
    "risk_score",
    "risk_level",
    "status",
    "message_type",
    "category",
    "area_description",
    "affected_zones",
    "same_codes",
    "ugc_codes",
    "sender",
    "web",
    "sent",
    "effective",
    "onset",
    "expires",
    "ends",
    "instruction",
    "response",
    "source",
)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def clean(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _canonical_map(values: tuple[str, ...], *, lower: bool = False) -> dict[str, str]:
    if lower:
        return {value.lower(): value.lower() for value in values}
    return {value.lower(): value for value in values}


SEVERITY_CANONICAL = _canonical_map(SEVERITIES)
URGENCY_CANONICAL = _canonical_map(URGENCIES)
CERTAINTY_CANONICAL = _canonical_map(CERTAINTIES)
STATUS_CANONICAL = _canonical_map(STATUSES, lower=True)
MESSAGE_TYPE_CANONICAL = _canonical_map(MESSAGE_TYPES, lower=True)
REGION_CANONICAL = _canonical_map(REGIONS)


def parse_list(value: object, *, canonical: dict[str, str] | None = None) -> list[str]:
    if isinstance(value, (list, tuple)):
        items = [str(item) for item in value]
    else:
        items = re.split(r"[\r\n,]+", str(value or ""))
    out: list[str] = []
    for item in items:
        word = clean(item)
        if not word:
            continue
        if canonical is not None:
            mapped = canonical.get(word.lower())
            if mapped is None:
                raise ValueError(f"unsupported value {word!r}; expected one of {', '.join(canonical.values())}")
            word = mapped
        if len(word) > MAX_ITEM_LENGTH:
            raise ValueError(f"list value exceeds {MAX_ITEM_LENGTH} characters: {word[:40]!r}")
        if word not in out:
            out.append(word)
    if len(out) > MAX_LIST_ITEMS:
        raise ValueError(f"at most {MAX_LIST_ITEMS} values are accepted")
    return out


def parse_state_list(value: object) -> list[str]:
    states = parse_list(value)
    for code in states:
        if not re.fullmatch(r"[A-Za-z]{2}", code):
            raise ValueError(f"state must be a two-letter US state code, got {code!r}")
    return [code.upper() for code in states]


def parse_point(value: object) -> str:
    point = clean(value)
    if not point:
        return ""
    if not re.fullmatch(r"-?\d+\.\d+,-?\d+\.\d+", point):
        raise ValueError("point must look like latitude,longitude with decimals, for example 39.7456,-97.0892")
    latitude, longitude = (float(part) for part in point.split(","))
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("point latitude must be -90 to 90 and longitude -180 to 180")
    return point


def parse_zone(value: object) -> str:
    zone = clean(value)
    if not zone:
        return ""
    if len(zone) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", zone):
        raise ValueError("zone must be a NOAA zone ID such as CAZ006 (letters, digits, hyphens or underscores)")
    return zone.upper()


def parse_region(value: object) -> str:
    region = clean(value)
    if not region:
        return ""
    mapped = REGION_CANONICAL.get(region.lower())
    if mapped is None:
        raise ValueError(f"region must be one of {', '.join(REGIONS)}")
    return mapped


def parse_min_risk_score(value: object) -> int:
    if value is None or str(value).strip() == "":
        return 0
    try:
        number = int(str(value).strip())
    except ValueError as exc:
        raise ValueError("min_risk_score must be an integer from 0 to 100") from exc
    if not 0 <= number <= 100:
        raise ValueError("min_risk_score must be between 0 and 100")
    return number


def parse_max_results(value: object) -> int:
    try:
        limit = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return limit


def parse_dedupe_hours(value: object) -> int:
    try:
        hours = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("dedupe_hours must be an integer between 1 and 720") from exc
    if not 1 <= hours <= 720:
        raise ValueError("dedupe_hours must be between 1 and 720")
    return hours


def build_input(
    *,
    severity: object = "Extreme,Severe",
    urgency: object = "",
    certainty: object = "",
    event_type: object = "",
    state: object = "",
    point: object = "",
    zone: object = "",
    region: object = "",
    active_only: bool = True,
    status: object = "actual",
    message_type: object = "alert",
    max_results: object = 25,
    include_risk_score: bool = True,
) -> dict:
    payload: dict = {
        "severity": parse_list(severity, canonical=SEVERITY_CANONICAL),
        "urgency": parse_list(urgency, canonical=URGENCY_CANONICAL),
        "certainty": parse_list(certainty, canonical=CERTAINTY_CANONICAL),
        "eventType": parse_list(event_type),
        "state": parse_state_list(state),
        "activeOnly": bool(active_only),
        "status": parse_list(status, canonical=STATUS_CANONICAL),
        "messageType": parse_list(message_type, canonical=MESSAGE_TYPE_CANONICAL),
        "maxResults": parse_max_results(max_results),
        "includeRiskScore": bool(include_risk_score),
    }
    point_value = parse_point(point)
    if point_value:
        payload["point"] = point_value
    zone_value = parse_zone(zone)
    if zone_value:
        payload["zone"] = zone_value
    region_value = parse_region(region)
    if region_value:
        payload["region"] = region_value
    return payload


def _parse_risk_score(value: object) -> int | float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number.is_integer():
        return int(number)
    return round(number, 2)


def risk_level(score: object) -> str:
    if not isinstance(score, (int, float)):
        return "Unknown"
    if score >= 85:
        return "Critical"
    if score >= 70:
        return "High"
    if score >= 50:
        return "Elevated"
    return "Low"


def _join_list(value: object) -> str:
    if isinstance(value, (list, tuple)):
        return "; ".join(clean(item) for item in value if clean(item))
    return clean(value)


def _geometry_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return text(value)


def normalize_row(row: object) -> dict | None:
    if not isinstance(row, dict) or row.get("status") == "no_results":
        return None
    alert_id = clean(row.get("alert_id"))
    event = clean(row.get("event"))
    area = clean(row.get("area_description"))
    if not (alert_id or (event and area)):
        return None
    fallback = ":".join(
        part for part in (event, area, clean(row.get("effective")), clean(row.get("expires"))) if part
    )
    alert_key = alert_id or fallback
    score = _parse_risk_score(row.get("risk_score"))
    return {
        "alert_key": alert_key,
        "alert_id": alert_id,
        "event": event,
        "headline": text(row.get("headline")),
        "description": text(row.get("description")),
        "instruction": text(row.get("instruction")),
        "response": clean(row.get("response")),
        "severity": clean(row.get("severity")),
        "urgency": clean(row.get("urgency")),
        "certainty": clean(row.get("certainty")),
        "risk_score": score,
        "risk_level": risk_level(score),
        "status": clean(row.get("status")),
        "message_type": clean(row.get("message_type")),
        "category": clean(row.get("category")),
        "area_description": area,
        "affected_zones": _join_list(row.get("affected_zones")),
        "same_codes": _join_list(row.get("same_codes")),
        "ugc_codes": _join_list(row.get("ugc_codes")),
        "sender": clean(row.get("sender")),
        "web": clean(row.get("web")),
        "sent": clean(row.get("sent")),
        "effective": clean(row.get("effective")),
        "onset": clean(row.get("onset")),
        "expires": clean(row.get("expires")),
        "ends": clean(row.get("ends")),
        "geometry_type": clean(row.get("geometry_type")),
        "coordinates": _geometry_text(row.get("coordinates")),
        "source": "noaa-weather-alerts-intelligence",
    }


SEVERITY_RANK = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1, "Unknown": 0}


def _matches(
    item: dict,
    *,
    severities: list[str],
    urgencies: list[str],
    certainties: list[str],
    events: list[str],
    min_score: int,
) -> bool:
    if severities and str(item.get("severity") or "").lower() not in {value.lower() for value in severities}:
        return False
    if urgencies and str(item.get("urgency") or "").lower() not in {value.lower() for value in urgencies}:
        return False
    if certainties and str(item.get("certainty") or "").lower() not in {value.lower() for value in certainties}:
        return False
    if events and str(item.get("event") or "").lower() not in {value.lower() for value in events}:
        return False
    if min_score > 0:
        score = item.get("risk_score")
        if not isinstance(score, (int, float)) or score < min_score:
            return False
    return True


def _sort_key(item: dict) -> tuple:
    score = item.get("risk_score")
    score_rank = -(score if isinstance(score, (int, float)) else -1)
    severity_rank = -SEVERITY_RANK.get(str(item.get("severity") or "").title(), 0)
    expires = str(item.get("expires") or "") or "9999"
    return (score_rank, severity_rank, expires, str(item.get("alert_key") or ""))


def parse_rows(
    response: object,
    *,
    severity: object = "",
    urgency: object = "",
    certainty: object = "",
    event_type: object = "",
    min_risk_score: object = 0,
) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    severities = parse_list(severity, canonical=SEVERITY_CANONICAL)
    urgencies = parse_list(urgency, canonical=URGENCY_CANONICAL)
    certainties = parse_list(certainty, canonical=CERTAINTY_CANONICAL)
    events = parse_list(event_type)
    min_score = parse_min_risk_score(min_risk_score)
    by_key: dict[str, dict] = {}
    for row in rows:
        item = normalize_row(row)
        if not item:
            continue
        if not _matches(
            item,
            severities=severities,
            urgencies=urgencies,
            certainties=certainties,
            events=events,
            min_score=min_score,
        ):
            continue
        existing = by_key.get(item["alert_key"])
        if existing is None:
            by_key[item["alert_key"]] = item
            continue
        old_score = existing.get("risk_score")
        new_score = item.get("risk_score")
        if isinstance(new_score, (int, float)) and (not isinstance(old_score, (int, float)) or new_score > old_score):
            by_key[item["alert_key"]] = item
    alerts = list(by_key.values())
    alerts.sort(key=_sort_key)
    return alerts


def apply_seen(
    alerts: list[dict],
    state: dict,
    *,
    dedupe_hours: int = 24,
    only_new: bool = True,
    now: float | None = None,
) -> tuple[list[dict], dict]:
    if not only_new:
        return alerts, state
    stamp = time.time() if now is None else now
    cutoff = stamp - dedupe_hours * 3600
    pruned: dict[str, dict] = {}
    for key, entry in (state or {}).items():
        if not isinstance(entry, dict):
            continue
        seen_at = entry.get("seen_at")
        risk_score = entry.get("risk_score")
        if not isinstance(seen_at, (int, float)) or seen_at < cutoff:
            continue
        pruned[key] = {"seen_at": seen_at, "risk_score": risk_score if isinstance(risk_score, (int, float)) else None}
    fresh: list[dict] = []
    for alert in alerts:
        key = str(alert.get("alert_key") or "")
        if not key:
            continue
        existing = pruned.get(key)
        new_score = alert.get("risk_score")
        if existing is not None:
            old_score = existing.get("risk_score")
            escalated = (
                isinstance(old_score, (int, float))
                and isinstance(new_score, (int, float))
                and new_score >= old_score + ESCALATION_DELTA
            )
            if not escalated:
                continue
        fresh.append(alert)
        pruned[key] = {
            "seen_at": stamp,
            "risk_score": new_score if isinstance(new_score, (int, float)) else None,
        }
    return fresh, pruned


def format_digest(alerts: list[dict]) -> str:
    if not alerts:
        return "NOAA weather alerts: 0 new alerts"
    blocks: list[str] = []
    for index, item in enumerate(alerts, start=1):
        score = item.get("risk_score")
        score_label = f"risk {score}" if isinstance(score, (int, float)) else ""
        level = item.get("risk_level")
        if not level or level == "Unknown":
            level = item.get("severity") or "Unranked"
        head = " | ".join(part for part in (level, score_label) if part)
        event = item.get("event") or "Weather alert"
        area = item.get("area_description") or "Unknown area"
        block = f"{index}. [{head}] {event} | {area}"
        if item.get("headline"):
            block += f"\nHeadline: {item['headline']}"
        meta = [
            f"Severity: {item['severity']}" if item.get("severity") else "",
            f"Urgency: {item['urgency']}" if item.get("urgency") else "",
            f"Certainty: {item['certainty']}" if item.get("certainty") else "",
        ]
        meta_line = " | ".join(part for part in meta if part)
        if meta_line:
            block += f"\n{meta_line}"
        if item.get("expires"):
            block += f"\nExpires: {item['expires']}"
        if item.get("sender"):
            block += f"\nSender: {item['sender']}"
        if item.get("instruction"):
            block += f"\nAction: {item['instruction']}"
        if item.get("web"):
            block += f"\nOfficial: {item['web']}"
        blocks.append(block)
    count = len(alerts)
    plural = "alert" if count == 1 else "alerts"
    return f"NOAA weather alerts: {count} new {plural}\n\n" + "\n\n".join(blocks) + f"\n\nPowered by {ACTOR_URL}"


def request_rows(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    separator = "&" if "?" in endpoint else "?"
    url = f"{endpoint}{separator}timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "noaa-weather-alerts-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<NOAA_ALERTS_EOF\n{value}\nNOAA_ALERTS_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def _load_state(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the NOAA Weather Alerts Intelligence Actor and save normalized alert rows.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("NOAA_ALERTS_APIFY_TOKEN"))
    parser.add_argument("--severity", default=os.environ.get("NOAA_ALERTS_SEVERITY", "Extreme,Severe"))
    parser.add_argument("--urgency", default=os.environ.get("NOAA_ALERTS_URGENCY", ""))
    parser.add_argument("--certainty", default=os.environ.get("NOAA_ALERTS_CERTAINTY", ""))
    parser.add_argument("--event-type", default=os.environ.get("NOAA_ALERTS_EVENT_TYPE", ""))
    parser.add_argument("--state", default=os.environ.get("NOAA_ALERTS_STATE", ""))
    parser.add_argument("--point", default=os.environ.get("NOAA_ALERTS_POINT", ""))
    parser.add_argument("--zone", default=os.environ.get("NOAA_ALERTS_ZONE", ""))
    parser.add_argument("--region", default=os.environ.get("NOAA_ALERTS_REGION", ""))
    parser.add_argument(
        "--include-inactive",
        action="store_true",
        default=not env_bool("NOAA_ALERTS_ACTIVE_ONLY", True),
        help="Include inactive alerts (sets activeOnly to false)",
    )
    parser.add_argument("--status", default=os.environ.get("NOAA_ALERTS_STATUS", "actual"))
    parser.add_argument("--message-type", default=os.environ.get("NOAA_ALERTS_MESSAGE_TYPE", "alert"))
    parser.add_argument("--max-results", type=int, default=env_int("NOAA_ALERTS_MAX_RESULTS", 25))
    parser.add_argument(
        "--exclude-risk-score",
        action="store_true",
        default=not env_bool("NOAA_ALERTS_INCLUDE_RISK_SCORE", True),
    )
    parser.add_argument("--min-risk-score", default=os.environ.get("NOAA_ALERTS_MIN_RISK_SCORE", "50"))
    parser.add_argument(
        "--only-new",
        action="store_true",
        default=env_bool("NOAA_ALERTS_ONLY_NEW", False),
        help="Drop alert keys already recorded in --state-path within --dedupe-hours",
    )
    parser.add_argument("--state-path", default=os.environ.get("NOAA_ALERTS_STATE_PATH", "noaa-alerts-seen.json"))
    parser.add_argument("--dedupe-hours", type=int, default=env_int("NOAA_ALERTS_DEDUPE_HOURS", 24))
    parser.add_argument("--output", default=os.environ.get("NOAA_ALERTS_OUTPUT_PATH", "noaa-alerts.json"))
    parser.add_argument("--csv-output", default=os.environ.get("NOAA_ALERTS_CSV_PATH", "noaa-alerts.csv"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("NOAA_ALERTS_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--timeout", type=int, default=env_int("NOAA_ALERTS_TIMEOUT", 300))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and filters without a request")
    args = parser.parse_args(argv)

    include_score = not args.exclude_risk_score
    try:
        payload = build_input(
            severity=args.severity,
            urgency=args.urgency,
            certainty=args.certainty,
            event_type=args.event_type,
            state=args.state,
            point=args.point,
            zone=args.zone,
            region=args.region,
            active_only=not args.include_inactive,
            status=args.status,
            message_type=args.message_type,
            max_results=args.max_results,
            include_risk_score=include_score,
        )
        min_score = parse_min_risk_score(args.min_risk_score)
        if min_score > 0 and not include_score:
            raise ValueError("min_risk_score requires risk scores (omit --exclude-risk-score)")
        dedupe_hours = parse_dedupe_hours(args.dedupe_hours)
        if args.timeout < 1:
            raise ValueError("timeout must be at least 1 second")
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(
            json.dumps(
                {
                    "endpoint": args.endpoint,
                    "input": payload,
                    "filters": {
                        "severity": payload.get("severity") or [],
                        "urgency": payload.get("urgency") or [],
                        "certainty": payload.get("certainty") or [],
                        "eventType": payload.get("eventType") or [],
                        "minRiskScore": min_score,
                        "onlyNew": bool(args.only_new),
                        "dedupeHours": dedupe_hours,
                    },
                },
                indent=2,
            )
        )
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_rows(args.endpoint, payload, args.token, probe=args.probe, timeout=args.timeout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    alerts = parse_rows(
        response,
        severity=payload.get("severity") or [],
        urgency=payload.get("urgency") or [],
        certainty=payload.get("certainty") or [],
        event_type=payload.get("eventType") or [],
        min_risk_score=min_score,
    )
    state_path = pathlib.Path(args.state_path)
    new_state = None
    if args.only_new:
        state = _load_state(state_path)
        alerts, new_state = apply_seen(alerts, state, dedupe_hours=dedupe_hours, only_new=True)

    digest = format_digest(alerts)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(alerts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    csv_path = pathlib.Path(args.csv_output)
    if csv_path.parent and not csv_path.parent.exists():
        csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in alerts:
            writer.writerow(row)

    if new_state is not None:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(new_state, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(alerts)} alert rows to {output_path} and {csv_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(alerts)),
                "digest": digest,
                "output_path": str(output_path),
                "csv_path": str(csv_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
