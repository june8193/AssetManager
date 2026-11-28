# -*- coding: utf-8 -*-
"""통합 테스트 러너(scripts/test.py) CLI 옵션 및 실행 오케스트레이션 단위 테스트."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import test as test_runner


def test_parse_args_defaults_and_e2e_flags():
    """기본 인자 및 --e2e, --e2e-only 플래그가 올바르게 파싱되는지 검증합니다."""
    default_args = test_runner.parse_args([])
    assert default_args.e2e is False
    assert default_args.e2e_only is False

    e2e_args = test_runner.parse_args(["--e2e"])
    assert e2e_args.e2e is True
    assert e2e_args.e2e_only is False

    e2e_only_args = test_runner.parse_args(["--e2e-only"])
    assert e2e_only_args.e2e_only is True


def test_run_suite_default_runs_backend_and_frontend_only(monkeypatch, tmp_path: Path):
    """기본 실행 시 백엔드(pytest)와 프론트엔드(vitest)만 실행되는지 검증합니다."""
    (tmp_path / "src" / "frontend" / "node_modules").mkdir(parents=True)
    calls = []

    def fake_run(cmd, cwd=None, shell=False, check=False):
        calls.append((cmd, Path(cwd), shell))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(test_runner.subprocess, "run", fake_run)

    exit_code = test_runner.run_suite(root_dir=tmp_path, include_e2e=False, e2e_only=False)

    assert exit_code == 0
    assert len(calls) == 2
    assert calls[0][0] == ["uv", "run", "python", "-m", "pytest"]
    assert calls[0][1] == tmp_path
    assert calls[1][0] == ["pnpm", "test", "--run"]
    assert calls[1][1] == tmp_path / "src" / "frontend"


def test_run_suite_with_e2e_runs_all_three_suites(monkeypatch, tmp_path: Path):
    """--e2e 옵션 시 백엔드, 프론트엔드, 공식 Playwright E2E가 순차 실행되는지 검증합니다."""
    (tmp_path / "src" / "frontend" / "node_modules").mkdir(parents=True)
    calls = []

    def fake_run(cmd, cwd=None, shell=False, check=False):
        calls.append((cmd, Path(cwd)))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(test_runner.subprocess, "run", fake_run)

    exit_code = test_runner.run_suite(root_dir=tmp_path, include_e2e=True, e2e_only=False)

    assert exit_code == 0
    assert len(calls) == 3
    assert calls[2] == (["pnpm", "test:e2e"], tmp_path / "src" / "frontend")


def test_run_suite_e2e_only_runs_only_playwright(monkeypatch, tmp_path: Path):
    """--e2e-only 옵션 시 공식 Playwright E2E 스위트만 실행되는지 검증합니다."""
    (tmp_path / "src" / "frontend" / "node_modules").mkdir(parents=True)
    calls = []

    def fake_run(cmd, cwd=None, shell=False, check=False):
        calls.append((cmd, Path(cwd)))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(test_runner.subprocess, "run", fake_run)

    exit_code = test_runner.run_suite(root_dir=tmp_path, include_e2e=False, e2e_only=True)

    assert exit_code == 0
    assert calls == [(["pnpm", "test:e2e"], tmp_path / "src" / "frontend")]


def test_run_suite_returns_nonzero_when_e2e_fails(monkeypatch, tmp_path: Path):
    """공식 E2E 스위트 실패 시 0이 아닌 종료 코드를 반환하는지 검증합니다."""
    (tmp_path / "src" / "frontend" / "node_modules").mkdir(parents=True)

    def fake_run(cmd, cwd=None, shell=False, check=False):
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(test_runner.subprocess, "run", fake_run)

    exit_code = test_runner.run_suite(root_dir=tmp_path, include_e2e=False, e2e_only=True)

    assert exit_code == 1
