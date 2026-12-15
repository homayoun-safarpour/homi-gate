"""check-outcome: a promised follow-up is MET, MISSED or UNKNOWN from exported ticket events.

The bad cases here are the twins of examples/outcome_met.json: the promise is the
same in every file, only the events or the record coverage change.
"""
import copy
import json
import random
from pathlib import Path

import pytest

from homi_gate.cli import main
from homi_gate.outcome import MET, MISSED, UNKNOWN, check_outcome, judge_outcome

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
README = (ROOT / "README.md").read_text(encoding="utf-8-sig")


def _bundle(name="outcome_met.json"):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def _verdicts(bundle):
    return {v["name"]: v["verdict"] for v in judge_outcome(bundle)}


@pytest.mark.parametrize(
    "name, expected",
    [
        ("outcome_met.json", {"route": MET, "reply": MET}),
        ("outcome_bot_only.json", {"route": MET, "reply": MISSED}),
        ("outcome_late_repair.json", {"route": MISSED, "reply": MET}),
        ("outcome_unknown_actor.json", {"route": MET, "reply": UNKNOWN}),
        ("outcome_records_end.json", {"route": UNKNOWN, "reply": UNKNOWN}),
    ],
)
def test_example_verdicts(name, expected):
    assert _verdicts(_bundle(name)) == expected


def test_good_twin_exits_0_and_every_bad_twin_exits_1(capsys):
    assert main(["check-outcome", str(EXAMPLES / "outcome_met.json")]) == 0
    assert "PASS check-outcome" in capsys.readouterr().out
    for bad in ("bot_only", "late_repair", "unknown_actor", "records_end"):
        assert main(["check-outcome", str(EXAMPLES / f"outcome_{bad}.json")]) == 1
        assert "FAIL check-outcome" in capsys.readouterr().err


def test_bot_reply_is_never_a_human_reply():
    bundle = _bundle("outcome_bot_only.json")
    assert all(e.get("actor") != "human" for e in bundle["events"])
    reply = [v for v in judge_outcome(bundle) if v["name"] == "reply"][0]
    assert reply["verdict"] == MISSED and reply["event"] is None


def test_late_repair_keeps_the_miss_and_names_the_late_event():
    route = judge_outcome(_bundle("outcome_late_repair.json"))[0]
    assert route["verdict"] == MISSED
    assert route["event"] == "e2" and "recovered late by event e2" in route["detail"]


def test_met_reply_gives_no_credit_for_a_missed_handoff():
    reasons = check_outcome(EXAMPLES / "outcome_late_repair.json")
    assert any(r.startswith("route: MISSED") for r in reasons)
    assert any(r.startswith("reply: MET, but this is no credit for route") for r in reasons)


def test_event_order_and_identical_duplicates_do_not_change_verdicts():
    for name in ("outcome_met.json", "outcome_late_repair.json", "outcome_bot_only.json"):
        base = _bundle(name)
        want = judge_outcome(base)
        rng = random.Random(7)
        for _ in range(20):
            shuffled = copy.deepcopy(base)
            rng.shuffle(shuffled["events"])
            shuffled["events"].append(copy.deepcopy(shuffled["events"][0]))
            assert judge_outcome(shuffled) == want


def test_same_id_with_different_content_fails_closed(tmp_path, capsys):
    bundle = _bundle()
    clash = dict(bundle["events"][0], group="Sales")
    bundle["events"].append(clash)
    with pytest.raises(ValueError, match="appears twice with different content"):
        judge_outcome(bundle)
    path = tmp_path / "clash.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    assert main(["check-outcome", str(path)]) == 1
    assert "appears twice" in capsys.readouterr().err


def test_deadline_is_inclusive_and_one_second_later_is_a_miss():
    bundle = _bundle()
    bundle["events"] = [{"id": "e1", "at": "2026-12-01T10:05:00Z", "kind": "group_assigned", "group": "Billing"}]
    assert _verdicts(bundle)["route"] == MET
    bundle["events"][0]["at"] = "2026-12-01T10:05:01Z"
    route = judge_outcome(bundle)[0]
    assert route["verdict"] == MISSED and route["event"] == "e1"


def test_duplicate_that_differs_only_in_json_type_fails_closed():
    bundle = _bundle()
    bundle["events"][0]["audit"] = True
    bundle["events"].append(dict(bundle["events"][0], audit=1))
    with pytest.raises(ValueError, match="appears twice with different content"):
        judge_outcome(bundle)


def test_one_microsecond_after_the_deadline_is_a_miss():
    bundle = _bundle()
    bundle["events"] = [{"id": "e1", "at": "2026-12-01T10:05:00.000001Z", "kind": "group_assigned", "group": "Billing"}]
    route = judge_outcome(bundle)[0]
    assert route["verdict"] == MISSED and route["event"] == "e1"


def test_event_at_the_promise_instant_in_another_zone_counts():
    bundle = _bundle()
    bundle["events"] = [{"id": "e1", "at": "2026-12-01T11:00:00+01:00", "kind": "group_assigned", "group": "Billing"}]
    assert _verdicts(bundle)["route"] == MET


def test_deadline_is_shown_in_utc_whatever_the_offset_of_the_promise():
    bundle = _bundle()
    bundle["promise"]["made_at"] = "2026-12-01T11:00:00+01:00"
    assert [v["deadline"] for v in judge_outcome(bundle)] == ["2026-12-01T10:05:00Z", "2026-12-02T10:00:00Z"]
    assert _verdicts(bundle) == {"route": MET, "reply": MET}


def test_replies_before_the_promise_never_count_or_cast_doubt():
    bundle = _bundle()
    route = bundle["events"][0]
    early_human = {"id": "h0", "at": "2026-12-01T09:50:00Z", "kind": "public_reply", "team": "Billing", "actor": "human"}
    inside_unknown = {"id": "u1", "at": "2026-12-01T12:00:00Z", "kind": "public_reply", "team": "Billing", "actor": "unknown"}
    bundle["events"] = [route, early_human, inside_unknown]
    reply = judge_outcome(bundle)[1]
    assert reply["verdict"] == UNKNOWN and reply["event"] == "u1"

    early_unknown = dict(inside_unknown, id="u0", at="2026-12-01T09:50:00Z")
    late_human = dict(early_human, id="h9", at="2026-12-02T10:00:01Z")
    bundle["events"] = [route, early_unknown, late_human]
    bundle["coverage"]["complete_until"] = "2026-12-03T10:00:00Z"
    reply = judge_outcome(bundle)[1]
    assert reply["verdict"] == MISSED and reply["event"] == "h9"


def test_other_time_zone_is_compared_as_the_same_instant():
    bundle = _bundle()
    bundle["events"] = [{"id": "e1", "at": "2026-12-01T11:04:00+01:00", "kind": "group_assigned", "group": "Billing"}]
    assert _verdicts(bundle)["route"] == MET


def test_event_before_the_promise_does_not_count():
    bundle = _bundle()
    bundle["events"] = [{"id": "e0", "at": "2026-12-01T09:59:00Z", "kind": "group_assigned", "group": "Billing"}]
    assert _verdicts(bundle)["route"] == MISSED


def test_another_group_or_team_does_not_count():
    bundle = _bundle()
    bundle["events"] = [
        {"id": "e1", "at": "2026-12-01T10:02:00Z", "kind": "group_assigned", "group": "Sales"},
        {"id": "e2", "at": "2026-12-01T12:00:00Z", "kind": "public_reply", "team": "Sales", "actor": "human"},
    ]
    assert _verdicts(bundle) == {"route": MISSED, "reply": MISSED}


def test_without_stated_coverage_nothing_is_called_missed():
    for coverage in (None, {}, {"complete_until": None}):
        bundle = _bundle("outcome_bot_only.json")
        if coverage is None:
            del bundle["coverage"]
        else:
            bundle["coverage"] = coverage
        assert _verdicts(bundle) == {"route": MET, "reply": UNKNOWN}


def test_a_human_reply_in_time_wins_over_an_unknown_one():
    bundle = _bundle("outcome_unknown_actor.json")
    bundle["events"].append(
        {"id": "e3", "at": "2026-12-01T12:00:00Z", "kind": "public_reply", "team": "Billing", "actor": "human"}
    )
    reply = judge_outcome(bundle)[1]
    assert reply["verdict"] == MET and reply["event"] == "e3"


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda b: b["promise"].update(made_at="2026-12-01T10:00:00"), "no UTC offset"),
        (lambda b: b["promise"].update(made_at="yesterday"), "not an ISO 8601 time"),
        (lambda b: b["promise"].update(made_at="2026-12-01T10:00Z"), "not an ISO 8601 time"),
        (lambda b: b["promise"].update(made_at="2026-12-01T10:00:00+00:00:30"), "not an ISO 8601 time"),
        (lambda b: b["events"][0].update(at="2026-12-01!10:02:00Z"), "not an ISO 8601 time"),
        (lambda b: b["events"][0].update(at="2026-12-01T10:05:00.0000001Z"), "at most microseconds"),
        (lambda b: b["events"][0].update(at="2026-13-01T10:02:00Z"), "not an ISO 8601 time"),
        (lambda b: b["promise"]["obligations"][0].update(within_minutes=5.5), "whole number above 0"),
        (lambda b: b["promise"]["obligations"][0].update(within_minutes=5.000000005), "whole number above 0"),
        (lambda b: b["promise"]["obligations"][0].update(within_minutes=10000000000), "too large"),
        (lambda b: b["promise"]["obligations"][0].update(kind=[]), "kind must be one of"),
        (lambda b: b["promise"]["obligations"][0].update(kind=None), "kind must be one of"),
        (lambda b: b["promise"].update(obligations=[]), "non-empty list"),
        (lambda b: b["promise"]["obligations"][0].update(within_minutes=0), "above 0"),
        (lambda b: b["promise"]["obligations"][0].update(within_minutes=True), "above 0"),
        (lambda b: b["promise"]["obligations"][0].update(kind="refund"), "kind must be one of"),
        (lambda b: b["promise"]["obligations"][1].update(name="route"), "appears twice"),
        (lambda b: b["events"][0].update(at=None), "ISO 8601 time string"),
        (lambda b: b["events"][1].update(actor="staff"), "actor must be one of"),
        (lambda b: b["events"][0].pop("id"), "non-empty string"),
        (lambda b: b.update(events="none"), "events must be a list"),
        (lambda b: b.update(coverage=[]), "coverage must be an object"),
        (lambda b: b.pop("promise"), "promise must be an object"),
    ],
)
def test_malformed_bundle_fails_closed(edit, message, tmp_path, capsys):
    bundle = _bundle()
    edit(bundle)
    with pytest.raises(ValueError, match=message):
        judge_outcome(bundle)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    assert main(["check-outcome", str(path)]) == 1
    assert "FAIL check-outcome" in capsys.readouterr().err


def test_missing_empty_and_non_json_files_exit_1(tmp_path, capsys):
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    listed = tmp_path / "list.json"
    listed.write_text("[]", encoding="utf-8")
    for path in (tmp_path / "absent.json", empty, broken, listed):
        assert main(["check-outcome", str(path)]) == 1
        assert "FAIL check-outcome" in capsys.readouterr().err


def test_readme_block_matches_real_reasons():
    start = README.index("FAIL check-outcome: examples/outcome_late_repair.json\n")
    block = README[start : README.index("```", start)].splitlines()[1:]
    shown = [ln.strip()[2:] for ln in block if ln.strip()]
    assert shown == check_outcome(EXAMPLES / "outcome_late_repair.json")


def test_readme_names_the_command_its_examples_and_its_limit():
    assert "| `check-outcome` |" in README
    for name in ("outcome_met.json", "outcome_bot_only.json", "outcome_late_repair.json"):
        assert f"examples/{name}" in README and (EXAMPLES / name).is_file()
    assert "`check-outcome` trusts the bundle" in README
