"""The version is written in three files. A release needs them to agree."""

import re
import tomllib
from pathlib import Path

import homi_gate

ROOT = Path(__file__).resolve().parents[1]


def _pyproject_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]["version"]


def test_package_version_matches_pyproject():
    assert homi_gate.__version__ == _pyproject_version()


def test_citation_version_matches_pyproject():
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    found = re.findall(r'^version: "([^"]+)"$', text, flags=re.MULTILINE)
    assert found == [_pyproject_version()]


def test_readme_citation_version_matches_pyproject():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    found = re.findall(r"^\s*version = \{([^}]+)\},$", text, flags=re.MULTILINE)
    assert found == [_pyproject_version()]


def test_publish_workflow_checks_before_it_uploads():
    text = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    assert 'test "$TAG" = "v$version"\n' in text
    assert "python -m pytest -q\n" in text
    assert text.index("python -m pytest -q") < text.index("upload-artifact")
    assert 'test "$code" -eq 1\n' in text


def test_publish_workflow_names_this_project():
    text = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    assert "url: https://pypi.org/p/homi-gate\n" in text
    assert "types: [published]" in text
    assert "workflow_dispatch" not in text


def test_readme_gives_the_pypi_install_line():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`python -m pip install homi-gate`" in text
