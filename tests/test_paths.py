"""Repo kökü denetimi ve girdi kanıtı özetleri (`pantarhei.paths`)."""
from __future__ import annotations

import hashlib

import pytest

from pantarhei.paths import ensure_repo_root, input_evidence, repo_root_of_package


def test_ensure_repo_root_passes_in_root_and_fails_elsewhere(tmp_path, monkeypatch):
    root = repo_root_of_package()
    assert root is not None
    monkeypatch.chdir(root)
    ensure_repo_root()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="repo kökünden"):
        ensure_repo_root()


def test_input_evidence_relative_keys_and_missing_skipped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "decisions").mkdir()
    f = tmp_path / "decisions" / "a.json"
    f.write_bytes(b'{"x": 1}\n')
    from pathlib import Path

    out = input_evidence(Path("decisions/a.json"), Path("decisions/yok.json"))
    assert out == {"decisions/a.json": hashlib.sha256(b'{"x": 1}\n').hexdigest()}
