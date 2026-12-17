# -*- coding: utf-8 -*-
"""운영 실행 스크립트(scripts/run_prod.py)의 단일 포트 전환 검증 테스트 모듈입니다."""

from unittest.mock import MagicMock

import scripts.run_prod as run_prod


def test_run_prod_builds_frontend_and_starts_single_backend_without_vite_preview(
    monkeypatch,
) -> None:
    """run_prod.main()은 프론트엔드 빌드 후 vite preview 없이 단일 백엔드만 실행해야 합니다."""
    run_calls: list[dict] = []
    popen_calls: list[dict] = []

    def fake_run(cmd, **kwargs):
        run_calls.append({"cmd": cmd, "kwargs": kwargs})
        result = MagicMock()
        result.returncode = 0
        return result

    fake_backend_proc = MagicMock()
    # 첫 poll()은 None(실행 중), 두 번째 poll()은 0(종료)으로 루프 탈출
    fake_backend_proc.poll.side_effect = [None, 0, 0]

    def fake_popen(cmd, **kwargs):
        popen_calls.append({"cmd": cmd, "kwargs": kwargs})
        return fake_backend_proc

    monkeypatch.setattr(run_prod.subprocess, "run", fake_run)
    monkeypatch.setattr(run_prod.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(run_prod.time, "sleep", lambda _sec: None)

    run_prod.main()

    assert len(run_calls) == 1
    build_cmd_str = " ".join(run_calls[0]["cmd"]) if isinstance(run_calls[0]["cmd"], list) else str(run_calls[0]["cmd"])
    assert "vite build" in build_cmd_str

    assert len(popen_calls) == 1
    backend_cmd = popen_calls[0]["cmd"]
    backend_cmd_str = " ".join(backend_cmd) if isinstance(backend_cmd, list) else str(backend_cmd)
    assert "src.backend.main" in backend_cmd_str
    assert "vite preview" not in backend_cmd_str

    backend_env = popen_calls[0]["kwargs"]["env"]
    assert backend_env["APP_ENV"] == "production"
    assert backend_env["ASSET_MANAGER_BACKEND_PORT"] == "8000"
    assert "ASSET_MANAGER_FRONTEND_PORT" not in backend_env
