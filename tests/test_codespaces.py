"""The Codespaces set-up that the README offers exists and installs the tool."""
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".devcontainer" / "devcontainer.json"
README = (ROOT / "README.md").read_text(encoding="utf-8-sig")


def test_devcontainer_is_plain_json_with_a_python_image_the_project_supports():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert set(config) == {"name", "image", "postCreateCommand", "waitFor"}
    image = config["image"]
    assert image.startswith("mcr.microsoft.com/devcontainers/python:")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["requires-python"] == ">=3.11"
    version = image.split(":", 1)[1].split("-")[1]
    assert tuple(int(part) for part in version.split(".")) >= (3, 11)


def test_devcontainer_installs_the_tool_with_its_test_extras():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["postCreateCommand"] == "pip install -e '.[dev]'"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert config["waitFor"] == "postCreateCommand"  # the terminal opens only after the install
    assert any(dep.startswith("pytest") for dep in project["optional-dependencies"]["dev"])
    assert project["scripts"]["homi-gate"] == "homi_gate.cli:main"
    from homi_gate.cli import main

    assert callable(main)


def test_readme_link_opens_this_repository_and_names_the_cost():
    link = "[open this repository in a GitHub Codespace](https://codespaces.new/homayoun-safarpour/homi-gate)"
    assert link in README
    assert "<!--" not in README[: README.index(link)]
    assert CONFIG.is_file()
    assert "bills a Codespace to the account that opens it, or to that account's organisation" in README
