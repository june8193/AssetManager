# -*- coding: utf-8 -*-
"""OAuth 2.1 권한 동의 화면 HTML 렌더링 모듈입니다."""

import html
from urllib.parse import urlsplit

from .oauth_service import ValidatedAuthorizeParams


def render_consent_html(
    *,
    validated: ValidatedAuthorizeParams,
    user_email: str,
    user_role: str,
    csrf_token: str,
) -> str:
    """클라이언트 이름, 리디렉션 호스트, MCP 권한 범위를 안내하는 HTML 동의 화면을 생성합니다.

    Args:
        validated: 검증 완료된 OAuth 2.1 인가 요청 파라미터 객체
        user_email: 로그인된 사용자의 정규화 이메일
        user_role: 사용자의 현재 화이트리스트 역할('admin' 또는 'viewer')
        csrf_token: 폼 제출 시 검증할 서명된 CSRF 토큰

    Returns:
        HTML 문서 문자열
    """
    client_name_esc = html.escape(validated.client.client_name, quote=True)
    redirect_host = urlsplit(validated.redirect_uri).netloc or validated.redirect_uri
    redirect_host_esc = html.escape(redirect_host, quote=True)
    user_email_esc = html.escape(user_email, quote=True)
    user_role_esc = html.escape(user_role, quote=True)
    scope_esc = html.escape(validated.scope, quote=True)

    hidden_fields = {
        "client_id": validated.client.client_id,
        "redirect_uri": validated.redirect_uri,
        "response_type": "code",
        "code_challenge": validated.code_challenge,
        "code_challenge_method": validated.code_challenge_method,
        "state": validated.state or "",
        "resource": validated.resource or "",
        "scope": validated.scope,
        "csrf_token": csrf_token,
    }
    hidden_inputs = "\n".join(
        f'<input type="hidden" name="{html.escape(k, quote=True)}" value="{html.escape(v, quote=True)}" />'
        for k, v in hidden_fields.items()
    )

    role_note = (
        "관리자(Admin) 권한: 포트폴리오·지출·시장 데이터 및 시스템 DB/로그 도구 전체(22종) 접근"
        if user_role == "admin"
        else "뷰어(Viewer) 권한: 포트폴리오·지출·시세 갱신 등 조회 도구(18종) 접근 (시스템 DB/로그 제외)"
    )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AssetManager MCP 접근 권한 동의</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; display: flex; align-items: center; justify-content: center; min-height: 100vh; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; max-width: 460px; width: 100%; padding: 28px; box-shadow: 0 20px 40px rgba(0,0,0,0.4); }}
    h1 {{ font-size: 1.25rem; margin: 0 0 12px; color: #f8fafc; }}
    .meta {{ background: #0f172a; border: 1px solid #334155; border-radius: 8px; padding: 14px; margin: 16px 0; font-size: 0.9rem; line-height: 1.6; }}
    .meta strong {{ color: #93c5fd; }}
    .scope {{ background: #172554; border: 1px solid #1d4ed8; border-radius: 8px; padding: 12px 14px; font-size: 0.875rem; margin-bottom: 20px; }}
    .actions {{ display: flex; gap: 12px; }}
    button {{ flex: 1; padding: 11px 16px; border-radius: 8px; border: none; font-weight: 600; font-size: 0.95rem; cursor: pointer; }}
    .approve {{ background: #2563eb; color: #ffffff; }}
    .deny {{ background: #334155; color: #e2e8f0; }}
  </style>
</head>
<body>
  <main class="card">
    <h1>MCP 접근 권한 요청</h1>
    <p>외부 애플리케이션이 AssetManager MCP 서버에 연결하려고 합니다.</p>
    <div class="meta">
      <div><strong>클라이언트:</strong> {client_name_esc}</div>
      <div><strong>리디렉션 호스트:</strong> {redirect_host_esc}</div>
      <div><strong>로그인 계정:</strong> {user_email_esc} ({user_role_esc})</div>
      <div><strong>요청 범위(Scope):</strong> {scope_esc}</div>
    </div>
    <div class="scope">
      {html.escape(role_note)}
    </div>
    <form method="post" action="/oauth/authorize">
      {hidden_inputs}
      <div class="actions">
        <button type="submit" name="decision" value="deny" class="deny">거절</button>
        <button type="submit" name="decision" value="approve" class="approve">승인 및 연결</button>
      </div>
    </form>
  </main>
</body>
</html>"""
