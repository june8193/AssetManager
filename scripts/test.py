"""백엔드(pytest), 프론트엔드(vitest), 공식 E2E(playwright) 테스트 스위트를 통합 실행하는 스크립트.

기본 실행 시 백엔드와 프론트엔드 단위·통합 테스트를 순차 실행하며,
``--e2e`` 또는 ``--e2e-only`` 옵션으로 격리 환경 기반 공식 Playwright E2E 스위트를 함께 또는 단독으로 실행합니다.
"""

import argparse
from pathlib import Path
import subprocess
import sys


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """CLI 인자를 파싱합니다.

    Args:
        argv: 파싱할 인자 목록. ``None``이면 ``sys.argv[1:]``를 사용합니다.

    Returns:
        파싱된 ``argparse.Namespace`` 객체.
    """
    parser = argparse.ArgumentParser(description="AssetManager 통합 테스트 러너")
    parser.add_argument(
        "--e2e",
        action="store_true",
        help="백엔드·프론트엔드 테스트 후 공식 Playwright E2E 스위트를 함께 실행합니다.",
    )
    parser.add_argument(
        "--e2e-only",
        action="store_true",
        help="공식 Playwright E2E 스위트만 단독으로 실행합니다.",
    )
    return parser.parse_args(argv)


def ensure_frontend_dependencies(frontend_dir: Path, use_shell: bool) -> None:
    """프론트엔드 ``node_modules``가 없을 경우 ``pnpm install``을 실행합니다.

    Args:
        frontend_dir: 프론트엔드 프로젝트 루트 경로.
        use_shell: Windows 환경 여부 등에 따른 ``subprocess.run`` shell 플래그.
    """
    if not (frontend_dir / "node_modules").exists():
        print("   -> node_modules not found. Installing dependencies with pnpm...")
        subprocess.run(["pnpm", "install"], cwd=frontend_dir, shell=use_shell, check=True)


def run_suite(
    root_dir: Path | None = None,
    include_e2e: bool = False,
    e2e_only: bool = False,
) -> int:
    """선택된 테스트 스위트들을 순차 실행하고 종료 코드를 반환합니다.

    Args:
        root_dir: 레포지토리 루트 경로. ``None``이면 현재 파일 기준 상위 디렉토리를 사용합니다.
        include_e2e: ``True``이면 백엔드·프론트엔드 테스트 후 공식 E2E 스위트도 실행합니다.
        e2e_only: ``True``이면 공식 E2E 스위트만 실행합니다.

    Returns:
        모든 실행 스위트가 성공하면 ``0``, 하나라도 실패하면 ``1``.
    """
    resolved_root = Path(root_dir) if root_dir is not None else Path(__file__).resolve().parent.parent
    frontend_dir = resolved_root / "src" / "frontend"
    use_shell = sys.platform == "win32"

    stages: list[tuple[str, list[str], Path, bool]] = []
    if not e2e_only:
        stages.append(("Backend Tests", ["uv", "run", "python", "-m", "pytest"], resolved_root, False))
        stages.append(("Frontend Tests", ["pnpm", "test", "--run"], frontend_dir, use_shell))
    if include_e2e or e2e_only:
        stages.append(("E2E Tests", ["pnpm", "test:e2e"], frontend_dir, use_shell))

    print("\n" + "=" * 50)
    print("   AssetManager Full Test Suite")
    print("=" * 50)

    results: list[tuple[str, int]] = []
    frontend_checked = False
    total = len(stages)

    for idx, (label, cmd, cwd, stage_shell) in enumerate(stages, start=1):
        print(f"\n[{idx}/{total}] Running {label}...")
        if cwd == frontend_dir and not frontend_checked:
            ensure_frontend_dependencies(frontend_dir, use_shell)
            frontend_checked = True
        completed = subprocess.run(cmd, cwd=cwd, shell=stage_shell)
        results.append((label, completed.returncode))

    print("\n" + "=" * 50)
    print("          Test Summary")
    print("-" * 50)

    all_passed = True
    for label, returncode in results:
        if returncode == 0:
            print(f"✅ {label}: PASSED")
        else:
            print(f"❌ {label}: FAILED")
            all_passed = False

    print("=" * 50 + "\n")
    return 0 if all_passed else 1


def main(argv: list[str] | None = None) -> None:
    """통합 테스트 러너 CLI 진입점입니다.

    Args:
        argv: CLI 인자 목록. ``None``이면 ``sys.argv[1:]``를 사용합니다.
    """
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except AttributeError:
            pass

    args = parse_args(argv)
    exit_code = run_suite(include_e2e=args.e2e, e2e_only=args.e2e_only)
    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
