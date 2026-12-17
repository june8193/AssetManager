"""운영 환경에서 프론트엔드를 빌드하고 단일 포트 FastAPI 서버를 구동·관리하는 스크립트.

이 스크립트는 실제 운영 데이터베이스(src/assets.db)를 사용하도록 설정을 강제하며,
프론트엔드 정적 자산을 빌드한 뒤 단일 포트(8000) FastAPI 서버로 API와 UI를 함께 서빙합니다.
"""

import os
from pathlib import Path
import subprocess
import sys
import time


def get_version(root_dir: Path | str) -> str:
    """pyproject.toml 파일에서 버전을 추출합니다."""
    try:
        pyproject_path = Path(root_dir) / "pyproject.toml"
        if pyproject_path.exists():
            with open(pyproject_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip().startswith("version ="):
                        return line.split("=")[1].strip().strip('"').strip("'")
    except Exception as e:
        print(f"⚠️ 버전 정보 읽기 실패: {e}")
    return "0.0.0"


def main() -> None:
    """프론트엔드를 빌드하고 운영용 단일 포트(8000) FastAPI 서버를 실행합니다."""
    root_dir = Path(__file__).parent.parent.absolute()
    frontend_dir = root_dir / "src" / "frontend"

    backend_port = 8000

    env = os.environ.copy()
    env.pop("ASSET_MANAGER_FRONTEND_PORT", None)
    env["ASSET_MANAGER_BACKEND_PORT"] = str(backend_port)
    env["VITE_API_PORT"] = str(backend_port)
    env["VITE_API_URL"] = "/api"
    env["VITE_APP_VERSION"] = get_version(root_dir)
    env["APP_ENV"] = "production"  # 운영 DB(src/assets.db) 및 Fail-Closed 인증 강제

    print("\n" + "=" * 50)
    print("   AssetManager PRODUCTION Server (Single Port)")
    print(f"   URL:      http://localhost:{backend_port}")
    print("   Database: 운영 (src/assets.db)")
    print("=" * 50)

    # 1. 프론트엔드 빌드 (dist 생성)
    print("\n[1/2] Building Frontend (dist)...")
    build_result = subprocess.run(
        "npx vite build",
        cwd=str(frontend_dir),
        env=env,
        shell=True,
    )
    if build_result.returncode != 0:
        print("❌ 프론트엔드 빌드에 실패했습니다. 서버 구동을 중단합니다.")
        sys.exit(1)

    # 2. 단일 포트 FastAPI 백엔드 서버 실행 (정적 자산 및 SPA fallback 포함)
    print(f"\n[2/2] Starting Single-Port Server (FastAPI) on port {backend_port}...")
    backend_process = subprocess.Popen(
        ["uv", "run", "python", "-m", "src.backend.main"],
        cwd=str(root_dir),
        env=env,
        text=True,
    )

    print("\n" + "-" * 50)
    print(" 운영 서버가 단일 포트(8000)로 구동되었습니다. 종료하려면 Ctrl+C를 누르세요.")
    print("-" * 50 + "\n")

    try:
        while True:
            if backend_process.poll() is not None:
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n🛑 종료 요청 수신. 서버를 정지합니다...")
    finally:
        if backend_process.poll() is None:
            backend_process.terminate()
        print("✅ 운영 서버가 안전하게 종료되었습니다.")


if __name__ == "__main__":
    main()
