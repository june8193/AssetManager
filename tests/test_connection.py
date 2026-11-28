import os
import sys
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

# 프로젝트 루트를 path에 추가
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.backend.main import app
from src.backend.routers.connection import get_kiwoom_client

client = TestClient(app)


def test_api_connection_success():
    """API 연결 테스트 엔드포인트가 성공할 때의 동작을 검증합니다."""
    mock_results = [
        {
            "broker": "키움",
            "account": "1234-5678",
            "token_success": True,
            "api_success": True,
            "message": "연결 성공",
            "acct_no": "1234567810",
        }
    ]
    mock_client = MagicMock()
    mock_client.check_all_connections = AsyncMock(return_value=mock_results)
    app.dependency_overrides[get_kiwoom_client] = lambda: mock_client
    try:
        response = client.get("/api/connection/test")
    finally:
        app.dependency_overrides.pop(get_kiwoom_client, None)

    mock_client.check_all_connections.assert_awaited_once()
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["data"] == mock_results


def test_api_connection_failure():
    """API 연결 테스트 중 예외가 발생했을 때 500 에러를 반환하는지 검증합니다."""
    mock_client = MagicMock()
    mock_client.check_all_connections = AsyncMock(side_effect=Exception("API 서버 오류"))
    app.dependency_overrides[get_kiwoom_client] = lambda: mock_client
    try:
        response = client.get("/api/connection/test")
    finally:
        app.dependency_overrides.pop(get_kiwoom_client, None)

    mock_client.check_all_connections.assert_awaited_once()
    assert response.status_code == 500
    data = response.json()
    assert "연결 테스트 중 오류가 발생했습니다" in data["detail"]
