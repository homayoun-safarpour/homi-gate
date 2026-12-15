"""A JSON list may be written on one line or indented. Both are the same record."""

import json

from homi_gate.cli import main

GOOD = {"status": "complete", "completion_bit": True, "truncated": False, "proof_path": "out/report.md"}
CUT = {"status": "truncated", "completion_bit": False, "truncated": True}


def test_indented_json_list_is_read(tmp_path):
    path = tmp_path / "run.json"
    path.write_text(json.dumps([GOOD], indent=2), encoding="utf-8")
    assert main(["check-completion", str(path)]) == 0


def test_indented_json_list_still_fails_on_a_cut_off_record(tmp_path):
    path = tmp_path / "run.json"
    path.write_text(json.dumps([GOOD, CUT], indent=2), encoding="utf-8")
    assert main(["check-completion", str(path)]) == 1


def test_jsonl_file_is_never_read_as_one_json_value(tmp_path):
    path = tmp_path / "run.jsonl"
    path.write_text(json.dumps([GOOD]), encoding="utf-8")
    assert main(["check-completion", str(path)]) == 1


def test_broken_json_fails(tmp_path):
    path = tmp_path / "run.json"
    path.write_text("[\n  {\"status\": \"complete\"\n", encoding="utf-8")
    assert main(["check-completion", str(path)]) == 1
