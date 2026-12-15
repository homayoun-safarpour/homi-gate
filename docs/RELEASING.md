# Releasing to PyPI

The package is on PyPI since 0.2.0 (15 December 2026): https://pypi.org/project/homi-gate/. The workflow `.github/workflows/publish.yml` publishes each release. It uses PyPI trusted publishing, so no long-lived PyPI password or token is stored anywhere.

## One-time set-up, by the owner

This set-up is done. It is kept here as a record.

1. On GitHub, open the repository settings, then Environments, and create an environment called `pypi`. Add yourself as a required reviewer, so no release is published without your click. Do this first: the PyPI step below trusts whatever runs in that environment.
2. On PyPI, sign in and open "Publishing". Add a pending trusted publisher with these values:
   - PyPI project name: `homi-gate`
   - Owner: `homayoun-safarpour`
   - Repository name: `homi-gate`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`

## Each release

1. Change the version in `pyproject.toml`, `src/homi_gate/__init__.py`, `CITATION.cff` and the citation in `README.md`, and merge the change to `main`. The test `tests/test_release_version.py` fails when they differ.
2. On GitHub, make a release whose tag is `v` plus that version, for example `v0.2.0`.
3. The workflow refuses to build when the tag and the version differ, or when the tagged commit is not on `main`. It builds the package, installs the built wheel, runs one passing and one failing example, runs the tests, and prints SHA-256 checksums. It then waits for your approval of the `pypi` environment. After you approve, it publishes to PyPI.

A pre-release uploads nothing.
