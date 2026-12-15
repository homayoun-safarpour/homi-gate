from pathlib import Path

from homi_gate.cli import main

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8-sig")
FAIL = ROOT / "examples" / "fail.json"


def test_readme_h1_matches_repo_name():
    assert README.lstrip().startswith("# homi-gate\n")


def test_readme_opens_with_a_reproducible_example():
    pip_at = README.find("pip install")
    later_at = README.find("## The problem")
    assert 0 <= pip_at < later_at
    lines = [ln for ln in README.splitlines() if ln.strip()]
    assert lines[1].startswith("**") and lines[1].endswith("**")
    head = "\n".join(README.splitlines()[:26])
    assert "# homi-gate" in head
    assert "Homayoun Safarpour" in head
    assert "https://homayoun-safarpour.github.io/#homi" in head
    assert "(https://github.com/homayoun-safarpour/homi-gate/blob/main/examples/doppelganger.jsonl)" in head
    assert "(https://github.com/homayoun-safarpour/homi-gate/blob/main/tests/test_completion.py)" in head
    assert (ROOT / "examples" / "doppelganger.jsonl").is_file()
    assert "git clone https://github.com/homayoun-safarpour/homi-gate" in head
    assert "pip install -e" in head
    assert "homi-gate check-completion examples/fail.json" in head
    assert "truncated=true" in head
    assert "completion_bit=false" in head
    assert "docs/INTERVIEW.md" not in head
    assert "Hire-signal" not in head
    assert "\u2014" not in head


def test_readme_stranger_fail_is_untrusted():
    code = main(["check-completion", str(FAIL)])
    assert code == 1


def test_readme_fail_block_matches_real_reasons():
    from homi_gate.cli import check_completion

    start = README.index("FAIL check-completion: examples/fail.json\n")
    block = README[start : README.index("```", start)].splitlines()[1:]
    shown = [ln.strip()[2:] for ln in block if ln.strip()]
    assert shown == check_completion(FAIL)
