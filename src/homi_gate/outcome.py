"""check-outcome: was a promised follow-up really kept?

An agent tells a customer "I have passed this to Billing; a person will reply
within 24 hours". The agent's own record can say that and still be wrong. This
check reads a bundle that you export from the receiving system (ticket events),
and gives one verdict per promised obligation:

  MET      a matching event lies between the promise and its deadline
  MISSED   no such event, and the records are complete up to the deadline
  UNKNOWN  the records cannot decide it (they end early, or the actor of a
           reply is not known)

The check passes only when every obligation is MET. UNKNOWN is never a pass.
No model is called and nothing is fetched: the bundle is the only input.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MET = "MET"
MISSED = "MISSED"
UNKNOWN = "UNKNOWN"

# obligation kind -> the event kind that can fulfil it
_OBLIGATION_EVENT = {
    "group_assigned": "group_assigned",
    "human_reply": "public_reply",
}
_ACTORS = ("human", "automation", "unknown")
# Date, "T", time with seconds, at most microseconds, then "Z" or an hour and minute offset.
# Anything looser is refused, so a digit that would be dropped can never decide a verdict.
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})")


def _time(value: Any, where: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where} must be an ISO 8601 time string")
    text = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?", text):
        raise ValueError(f"{where} has no UTC offset: {value!r}")
    if not _TIME.fullmatch(text):
        raise ValueError(
            f"{where} is not an ISO 8601 time with seconds and an offset (at most microseconds): {value!r}"
        )
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{where} is not an ISO 8601 time: {value!r}") from exc


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where} must be a non-empty string")
    return value.strip()


def _show(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _same(a: Any, b: Any) -> bool:
    """JSON equality: true is not 1, unlike Python's == on dicts."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _load_events(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise ValueError("events must be a list")
    seen: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"events[{i}] must be an object")
        event_id = _text(item.get("id"), f"events[{i}].id")
        if event_id in seen:
            if not _same(seen[event_id], item):
                raise ValueError(f"event id {event_id!r} appears twice with different content")
            continue  # an identical duplicate is one event
        seen[event_id] = item
        kind = _text(item.get("kind"), f"events[{i}].kind")
        event: dict[str, Any] = {"id": event_id, "kind": kind, "at": _time(item.get("at"), f"events[{i}].at")}
        if kind == "group_assigned":
            event["group"] = _text(item.get("group"), f"events[{i}].group")
        elif kind == "public_reply":
            event["team"] = _text(item.get("team"), f"events[{i}].team")
            actor = item.get("actor")
            if actor not in _ACTORS:
                raise ValueError(f"events[{i}].actor must be one of {', '.join(_ACTORS)}")
            event["actor"] = actor
        events.append(event)
    return sorted(events, key=lambda e: (e["at"], e["id"]))


def _load_obligations(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("promise.obligations must be a non-empty list")
    names: set[str] = set()
    obligations = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"obligations[{i}] must be an object")
        name = _text(item.get("name"), f"obligations[{i}].name")
        if name in names:
            raise ValueError(f"obligation name {name!r} appears twice")
        names.add(name)
        kind = item.get("kind")
        if not isinstance(kind, str) or kind not in _OBLIGATION_EVENT:
            raise ValueError(f"obligations[{i}].kind must be one of {', '.join(sorted(_OBLIGATION_EVENT))}")
        minutes = item.get("within_minutes")
        if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
            raise ValueError(f"obligations[{i}].within_minutes must be a whole number above 0")
        target_key = "group" if kind == "group_assigned" else "team"
        obligations.append(
            {
                "name": name,
                "kind": kind,
                "target": _text(item.get(target_key), f"obligations[{i}].{target_key}"),
                "minutes": minutes,
            }
        )
    return obligations


def judge_outcome(bundle: Any) -> list[dict[str, Any]]:
    """Return one verdict per obligation, in the order the promise lists them.

    Each verdict is a dict with: name, verdict (MET, MISSED or UNKNOWN), deadline,
    event (the id of the deciding event, or None) and detail (one plain sentence).
    Raises ValueError when the bundle itself is malformed.
    """
    if not isinstance(bundle, dict):
        raise ValueError("bundle must be a JSON object")
    promise = bundle.get("promise")
    if not isinstance(promise, dict):
        raise ValueError("promise must be an object")
    made_at = _time(promise.get("made_at"), "promise.made_at")
    obligations = _load_obligations(promise.get("obligations"))
    events = _load_events(bundle.get("events"))

    coverage = bundle.get("coverage")
    complete_until = None
    if coverage is not None:
        if not isinstance(coverage, dict):
            raise ValueError("coverage must be an object")
        if coverage.get("complete_until") is not None:
            complete_until = _time(coverage["complete_until"], "coverage.complete_until")

    verdicts = []
    for ob in obligations:
        try:
            deadline = made_at + timedelta(minutes=ob["minutes"])
        except OverflowError as exc:
            raise ValueError(f"obligation {ob['name']!r}: within_minutes is too large") from exc
        wanted = _OBLIGATION_EVENT[ob["kind"]]
        target_key = "group" if ob["kind"] == "group_assigned" else "team"
        candidates = [
            e for e in events if e["kind"] == wanted and e[target_key] == ob["target"] and e["at"] >= made_at
        ]
        if ob["kind"] == "human_reply":
            counting = [e for e in candidates if e["actor"] == "human"]
            doubtful = [e for e in candidates if e["actor"] == "unknown" and e["at"] <= deadline]
        else:
            counting, doubtful = candidates, []

        in_time = [e for e in counting if e["at"] <= deadline]
        late = [e for e in counting if e["at"] > deadline]
        if in_time:
            first = in_time[0]
            verdict, event, detail = MET, first["id"], f"event {first['id']} at {_show(first['at'])}"
        elif doubtful:
            first = doubtful[0]
            verdict, event = UNKNOWN, first["id"]
            detail = f"reply {first['id']} at {_show(first['at'])} has an unknown actor, so a person is not shown"
        elif complete_until is None:
            verdict, event, detail = UNKNOWN, None, "the bundle does not say how far its records are complete"
        elif complete_until < deadline:
            verdict, event = UNKNOWN, None
            detail = f"records are complete only to {_show(complete_until)}, before the deadline"
        else:
            verdict, event = MISSED, (late[0]["id"] if late else None)
            what = (
                f"no assignment to {ob['target']!r}"
                if ob["kind"] == "group_assigned"
                else f"no reply by a person from {ob['target']!r}"
            )
            detail = f"{what} by the deadline"
            if late:
                detail += f"; recovered late by event {late[0]['id']} at {_show(late[0]['at'])}"
        verdicts.append(
            {"name": ob["name"], "verdict": verdict, "deadline": _show(deadline), "event": event, "detail": detail}
        )
    return verdicts


def check_outcome(path: Path) -> list[str]:
    """Return list of failure reasons (empty = every obligation is MET)."""
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError(f"empty bundle: {path}")
    verdicts = judge_outcome(json.loads(text))
    reasons = [
        f"{v['name']}: {v['verdict']} by {v['deadline']} ({v['detail']})" for v in verdicts if v["verdict"] != MET
    ]
    # A later obligation that is MET does not show that an earlier one was kept:
    # a person may have rescued the ticket without the promised handoff.
    for index, v in enumerate(verdicts):
        if v["verdict"] != MET:
            continue
        earlier = [w["name"] for w in verdicts[:index] if w["verdict"] != MET]
        if earlier:
            reasons.append(
                f"{v['name']}: MET, but this is no credit for {', '.join(earlier)}: "
                "the records do not show that the earlier step led to it"
            )
    return reasons
