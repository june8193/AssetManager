import React from 'react';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import SystemSettingsPage from './SystemSettingsPage';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';
import { makeSystemSettings, makeTaskStatus } from '../test/fixtures';

describe('SystemSettingsPage Component', () => {
  let fakeHttp;
  const mockSettingsData = makeSystemSettings();

  const installSettingsRoutes = (overrides = {}) => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/settings': mockSettingsData,
      'PUT /api/v1/system/settings': mockSettingsData,
      'POST /api/v1/system/settings/restore': mockSettingsData,
      'POST /api/v1/system/restart': { status: 'restarting', message: '서버 재시작 중' },
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /api/admin/oauth-clients': [],
      'GET /api/admin/oauth-connections': [],
      ...overrides,
    });
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    fakeHttp?.restore();
    vi.useRealTimers();
  });

  it('초기 진입 시 설정을 로드하고 폼 필드들을 평문으로 렌더링한다', async () => {
    installSettingsRoutes();
    const { container } = renderWithProviders(<SystemSettingsPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0].textContent).toBe('환경 설정');
    expect(container.firstElementChild.className).toContain('max-w-7xl');

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/v1/system/settings')).toBe(true);
    });

    expect(screen.getByDisplayValue('https://api.kiwoom.com')).toBeInTheDocument();
    expect(screen.getByDisplayValue('wss://api.kiwoom.com/ws')).toBeInTheDocument();
    expect(screen.getByDisplayValue('sqlite:///./src/assets.db')).toBeInTheDocument();
    expect(screen.getByDisplayValue('1234-5678')).toBeInTheDocument();
    expect(screen.getByDisplayValue('MY_APP_KEY')).toBeInTheDocument();
    expect(screen.getByDisplayValue('MY_SECRET_KEY')).toBeInTheDocument();
    expect(screen.getByDisplayValue('24')).toBeInTheDocument();
    expect(screen.getByDisplayValue('./backups')).toBeInTheDocument();
    expect(screen.getByDisplayValue('123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11')).toBeInTheDocument();
    expect(screen.getByDisplayValue('123456789, 987654321')).toBeInTheDocument();
    expect(screen.getByDisplayValue('NAVER_ID')).toBeInTheDocument();
    expect(screen.getByDisplayValue('NAVER_SECRET')).toBeInTheDocument();
    expect(document.querySelectorAll('input[type="password"]').length).toBe(0);
  });

  it('계좌 추가 및 삭제가 정상 동작한다', async () => {
    installSettingsRoutes();
    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getByDisplayValue('1234-5678')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /\+ 계좌 추가/i }));

    const accountInputs = screen.getAllByPlaceholderText(/계좌 번호/i);
    expect(accountInputs.length).toBe(2);

    fireEvent.change(accountInputs[1], { target: { value: '9999-8888' } });
    expect(accountInputs[1].value).toBe('9999-8888');

    const deleteBtns = screen.getAllByRole('button', { name: /계좌 삭제|삭제/i });
    fireEvent.click(deleteBtns[1]);

    expect(screen.getAllByPlaceholderText(/계좌 번호/i).length).toBe(1);
    expect(screen.queryByDisplayValue('9999-8888')).not.toBeInTheDocument();
  });

  it('구조화 폼 탭과 Raw TOML 탭 간 전환이 정상 동작한다', async () => {
    installSettingsRoutes();
    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getByDisplayValue('https://api.kiwoom.com')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /Raw TOML 편집/i }));
    const textarea = screen.getByRole('textbox', { name: /raw toml/i });
    expect(textarea).toBeInTheDocument();
    expect(textarea.value).toContain('base_url = "https://api.kiwoom.com"');

    fireEvent.click(screen.getByRole('tab', { name: /구조화 폼 편집/i }));
    expect(screen.getByDisplayValue('https://api.kiwoom.com')).toBeInTheDocument();
  });

  it('폼 탭에서 설정 저장 시 PUT /api/v1/system/settings(mode: form)를 호출하고 성공 피드백을 표시한다', async () => {
    installSettingsRoutes();
    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getByDisplayValue('https://api.kiwoom.com')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/v1/system/settings');
      expect(putReq).toBeDefined();
      expect(putReq.body.mode).toBe('form');
      expect(putReq.body.settings.base_url).toBe('https://api.kiwoom.com');
    });

    expect(await screen.findByText(/설정이 성공적으로 저장되었습니다/i)).toBeInTheDocument();
  });

  it('Raw 탭에서 설정 저장 시 PUT /api/v1/system/settings(mode: raw)를 호출한다', async () => {
    installSettingsRoutes();
    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Raw TOML 편집/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /Raw TOML 편집/i }));
    const textarea = screen.getByRole('textbox', { name: /raw toml/i });
    fireEvent.change(textarea, { target: { value: 'base_url = "https://new.kiwoom.com"\n' } });

    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/v1/system/settings');
      expect(putReq).toBeDefined();
      expect(putReq.body.mode).toBe('raw');
      expect(putReq.body.raw_toml).toBe('base_url = "https://new.kiwoom.com"\n');
    });
  });

  it('저장 실패 시 오류 메시지를 표시한다', async () => {
    installSettingsRoutes({
      'PUT /api/v1/system/settings': {
        status: 400,
        body: { detail: 'TOML 문법 오류: invalid syntax at line 2' },
      },
    });

    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /^설정 저장$/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    expect(await screen.findByText(/TOML 문법 오류: invalid syntax at line 2/i)).toBeInTheDocument();
  });

  it('has_backup이 false일 때 직전 설정 복원 버튼이 비활성화된다', async () => {
    installSettingsRoutes({
      'GET /api/v1/system/settings': makeSystemSettings({ has_backup: false }),
    });

    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      const restoreBtns = screen.getAllByRole('button', { name: /직전 설정 복원/i });
      expect(restoreBtns[0]).toBeDisabled();
    });
  });

  it('직전 설정 복원 클릭 시 Confirm 모달 확인 후 복원 API를 호출한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    installSettingsRoutes();

    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      const restoreBtns = screen.getAllByRole('button', { name: /직전 설정 복원/i });
      expect(restoreBtns[0]).not.toBeDisabled();
    });

    fireEvent.click(screen.getAllByRole('button', { name: /직전 설정 복원/i })[0]);

    const dialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '복원' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'POST' && r.pathname === '/api/v1/system/settings/restore')).toBe(true);
    });

    expect(await screen.findByText(/설정이 이전 백업본으로 복원되었습니다/i)).toBeInTheDocument();
  });

  it('서버 재시작 시 Confirm 모달 확인 후 재시작 API 및 헬스체크 폴링을 수행한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    installSettingsRoutes();

    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /^서버 재시작$/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /^서버 재시작$/i })[0]);

    const confirmDialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(confirmDialog).getByRole('button', { name: '재시작' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'POST' && r.pathname === '/api/v1/system/restart')).toBe(true);
    });

    expect(screen.getByText(/서버 재기동 중/i)).toBeInTheDocument();

    const restartDialog = screen.getByRole('dialog', { name: '서버 재기동 중...' });
    expect(restartDialog.tagName).toBe('DIALOG');
    expect(restartDialog).toHaveAttribute('open');
    expect(restartDialog).toHaveAttribute('closedby', 'none');
    expect(restartDialog).not.toHaveAttribute('role');
    expect(restartDialog).not.toHaveAttribute('aria-modal');

    await waitFor(
      () => {
        expect(fakeHttp.requests.some((r) => r.pathname === '/api/v1/system/tasks/status')).toBe(true);
      },
      { timeout: 3000 }
    );

    await waitFor(() => {
      expect(screen.queryByText(/서버 재기동 중/i)).not.toBeInTheDocument();
      expect(screen.getByText(/서버가 성공적으로 재기동되었습니다/i)).toBeInTheDocument();
    });
  });

  it('접근 권한 및 인증 관리 섹션에서 화이트리스트 편집, 본인 삭제 방지 및 저장을 수행한다', async () => {
    installSettingsRoutes({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'admin@example.com',
        name: 'Admin',
        role: 'admin',
        auth_method: 'session',
      },
      'PUT /api/v1/system/settings/auth-whitelist': makeSystemSettings({
        settings: {
          ...mockSettingsData.settings,
          auth: {
            ...mockSettingsData.settings.auth,
            admin_emails: ['admin@example.com'],
            viewer_emails: ['viewer@example.com', 'family@example.com'],
          },
        },
      }),
    });

    const { AuthProvider } = await import('../contexts/AuthContext');
    renderWithProviders(
      <AuthProvider>
        <SystemSettingsPage />
      </AuthProvider>
    );

    expect(await screen.findByText('접근 권한 및 인증 관리 ([auth])')).toBeInTheDocument();
    expect(await screen.findByText('****9876')).toBeInTheDocument();
    expect(screen.getByText('****1234')).toBeInTheDocument();
    expect(screen.getByText('admin@example.com')).toBeInTheDocument();

    // 본인 이메일 삭제 버튼은 비활성화되어 자가 잠금을 방지함
    const selfRemoveBtn = screen.getByRole('button', { name: /^admin@example\.com 제거$/i });
    expect(selfRemoveBtn).toBeDisabled();

    // co-admin 제거 및 viewer 추가
    fireEvent.click(screen.getByRole('button', { name: /^co-admin@example\.com 제거$/i }));
    const viewerInput = screen.getByPlaceholderText(/뷰어 이메일 추가/i);
    fireEvent.change(viewerInput, { target: { value: 'family@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: /뷰어 추가/i }));

    fireEvent.click(screen.getByRole('button', { name: /화이트리스트 저장/i }));

    await waitFor(() => {
      const putReq = fakeHttp.requests.find(
        (r) => r.method === 'PUT' && r.pathname === '/api/v1/system/settings/auth-whitelist'
      );
      expect(putReq).toBeDefined();
      expect(putReq.body.admin_emails).toEqual(['admin@example.com']);
      expect(putReq.body.viewer_emails).toEqual(['viewer@example.com', 'family@example.com']);
    });

    expect(await screen.findByText(/이메일 화이트리스트가 저장되었습니다/i)).toBeInTheDocument();
  });

  it('MCP API Key 원클릭 재발급 시 Confirm 모달 확인 후 1회 원문을 표시하고 클립보드 복사를 지원한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    installSettingsRoutes({
      'POST /api/v1/system/settings/mcp-api-key': {
        mcp_api_key: 'mcp_generated_once_token_9999',
        mcp_api_key_masked: '****9999',
        mcp_api_key_configured: true,
      },
    });

    renderWithProviders(<SystemSettingsPage />);

    await waitFor(() => {
      expect(screen.getByText('****1234')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /MCP API Key 재발급/i }));

    const confirmDialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(confirmDialog).getByRole('button', { name: '재발급' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    expect(await screen.findByText('mcp_generated_once_token_9999')).toBeInTheDocument();
    expect(screen.getByText('****9999')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /키 복사/i }));
    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledWith('mcp_generated_once_token_9999');
    });
  });

  it('사전 등록 OAuth 클라이언트 목록 조회, 생성(1회성 client_secret 복사) 및 삭제를 수행한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    let clients = [
      {
        id: 1,
        client_id: 'client-existing-1',
        client_name: 'Existing Client',
        redirect_uris: ['https://example.com/cb'],
        token_endpoint_auth_method: 'client_secret_post',
        has_client_secret: true,
        created_by_email: 'admin@example.com',
        created_at: '2026-12-20T10:00:00',
        last_used_at: null,
      },
    ];

    installSettingsRoutes({
      'GET /api/admin/oauth-clients': () => clients,
      'POST /api/admin/oauth-clients': (req) => {
        const created = {
          id: 2,
          client_id: 'client-new-2',
          client_name: req.body.client_name,
          redirect_uris: req.body.redirect_uris,
          token_endpoint_auth_method: 'client_secret_post',
          has_client_secret: true,
          created_by_email: 'admin@example.com',
          created_at: '2026-12-21T12:00:00',
          last_used_at: null,
          client_secret: 'sec_once_oauth_12345',
        };
        clients = [created, ...clients];
        return { status: 201, body: created };
      },
      'DELETE /api/admin/oauth-clients/client-existing-1': () => {
        clients = clients.filter((c) => c.client_id !== 'client-existing-1');
        return { status: 'deleted', client_id: 'client-existing-1' };
      },
    });

    renderWithProviders(<SystemSettingsPage />);

    expect(await screen.findByText('Existing Client')).toBeInTheDocument();
    expect(screen.getByText('client-existing-1')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/클라이언트 이름/i), {
      target: { value: 'Custom Claude' },
    });
    fireEvent.change(screen.getByPlaceholderText(/Redirect URI/i), {
      target: { value: 'https://claude.ai/api/mcp/auth_callback' },
    });
    fireEvent.click(screen.getByRole('button', { name: /클라이언트 발급/i }));

    expect(await screen.findByText('sec_once_oauth_12345')).toBeInTheDocument();
    expect(screen.getByText('Custom Claude')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Secret 복사/i }));
    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledWith('sec_once_oauth_12345');
    });

    fireEvent.click(screen.getByRole('button', { name: /Existing Client 삭제/i }));
    const deleteDialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(deleteDialog).getByRole('button', { name: '삭제' }));
    expect(confirmSpy).not.toHaveBeenCalled();

    await waitFor(() => {
      expect(screen.queryByText('Existing Client')).not.toBeInTheDocument();
    });
  });

  it('전체 사용자 OAuth 연결 목록을 조회하고 임의 연결을 강제 해제한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    let connections = [
      {
        id: 11,
        client_id: 'dcr-1',
        client_name: 'Gemini Mobile',
        is_dynamic: true,
        user_email: 'viewer@example.com',
        scope: 'mcp',
        created_at: '2026-12-20T09:00:00',
        last_used_at: '2026-12-21T10:30:00',
        revoked_at: null,
        is_revoked: false,
      },
      {
        id: 12,
        client_id: 'dcr-2',
        client_name: 'Old App',
        is_dynamic: true,
        user_email: 'admin@example.com',
        scope: 'mcp',
        created_at: '2026-12-19T09:00:00',
        last_used_at: null,
        revoked_at: '2026-12-20T08:00:00',
        is_revoked: true,
      },
    ];

    installSettingsRoutes({
      'GET /api/admin/oauth-connections': () => connections,
      'DELETE /api/admin/oauth-connections/11': () => {
        connections = connections.map((c) =>
          c.id === 11 ? { ...c, is_revoked: true, revoked_at: '2026-12-21T14:00:00' } : c
        );
        return { status: 'revoked', id: 11 };
      },
    });

    renderWithProviders(<SystemSettingsPage />);

    expect(await screen.findByText('Gemini Mobile')).toBeInTheDocument();
    expect(screen.getAllByText('viewer@example.com').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Old App')).toBeInTheDocument();

    const revokeBtn = screen.getByRole('button', { name: /Gemini Mobile 강제 해제/i });
    fireEvent.click(revokeBtn);

    const revokeDialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(revokeDialog).getByRole('button', { name: '강제 해제' }));
    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(
        fakeHttp.requests.some(
          (r) => r.method === 'DELETE' && r.pathname === '/api/admin/oauth-connections/11'
        )
      ).toBe(true);
    });

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /Gemini Mobile 강제 해제/i })).not.toBeInTheDocument();
    });
  });

  it('동적 리밸런싱 알림 섹션의 기본값을 표시하고 수정 후 form 저장 페이로드에 반영한다', async () => {
    const updatedSettings = makeSystemSettings({
      raw_toml: '[rebalancing_alert]\nenabled = false\ncheck_time = "08:15"\n',
    });
    installSettingsRoutes({
      'PUT /api/v1/system/settings': updatedSettings,
    });

    renderWithProviders(<SystemSettingsPage />);

    expect(await screen.findByText(/동적 리밸런싱 신호 알림/i)).toBeInTheDocument();

    const enabledToggle = screen.getByRole('checkbox', { name: /알림 활성화/i });
    const checkTimeInput = screen.getByLabelText(/검사 시각/i);
    const vixLookbackInput = screen.getByLabelText(/VIX 룩백 일수/i);
    const confirmDaysInput = screen.getByLabelText(/확정 거래일수/i);
    const cooldownInput = screen.getByLabelText(/미확정 쿨다운/i);
    const recoveryMddInput = screen.getByLabelText(/환원 MDD 기준/i);
    const recoveryVixInput = screen.getByLabelText(/환원 VIX 기준/i);
    const recoveryDaysInput = screen.getByLabelText(/환원 안착 일수/i);

    expect(enabledToggle).toBeChecked();
    expect(checkTimeInput).toHaveValue('07:30');
    expect(vixLookbackInput).toHaveValue(20);
    expect(confirmDaysInput).toHaveValue(3);
    expect(cooldownInput).toHaveValue(5);
    expect(recoveryMddInput).toHaveValue(-2);
    expect(recoveryVixInput).toHaveValue(20);
    expect(recoveryDaysInput).toHaveValue(20);

    // 1~3단계 기준표 확인 및 1단계 수정
    const stage1Mdd = screen.getByLabelText(/1단계 MDD 기준/i);
    const stage1Vix = screen.getByLabelText(/1단계 VIX 기준/i);
    const stage1Ratio = screen.getByLabelText(/1단계 목표 주식 비중/i);
    expect(stage1Mdd).toHaveValue(-9.5);
    expect(stage1Vix).toHaveValue(20);
    expect(stage1Ratio).toHaveValue(80);
    expect(screen.getByLabelText(/2단계 MDD 기준/i)).toHaveValue(-19);
    expect(screen.getByLabelText(/3단계 목표 주식 비중/i)).toHaveValue(95);

    fireEvent.click(enabledToggle);
    fireEvent.change(checkTimeInput, { target: { value: '08:15' } });
    fireEvent.change(vixLookbackInput, { target: { value: '15' } });
    fireEvent.change(confirmDaysInput, { target: { value: '4' } });
    fireEvent.change(cooldownInput, { target: { value: '7' } });
    fireEvent.change(recoveryMddInput, { target: { value: '-1.5' } });
    fireEvent.change(recoveryVixInput, { target: { value: '18' } });
    fireEvent.change(recoveryDaysInput, { target: { value: '25' } });
    fireEvent.change(stage1Mdd, { target: { value: '-10.5' } });
    fireEvent.change(stage1Vix, { target: { value: '22' } });
    fireEvent.change(stage1Ratio, { target: { value: '82' } });

    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    await waitFor(() => {
      const putReq = fakeHttp.requests.find(
        (r) => r.method === 'PUT' && r.pathname === '/api/v1/system/settings'
      );
      expect(putReq).toBeDefined();
      expect(putReq.body.mode).toBe('form');
      expect(putReq.body.settings.rebalancing_alert).toEqual({
        enabled: false,
        check_time: '08:15',
        vix_lookback_days: 15,
        confirm_days: 4,
        initial_alert_cooldown_days: 7,
        recovery_mdd_threshold: -1.5,
        recovery_vix_threshold: 18,
        recovery_confirm_days: 25,
        stages: [
          {
            stage: 1,
            name: '조정장',
            mdd_threshold: -10.5,
            vix_threshold: 22,
            target_stock_ratio: 82,
          },
          {
            stage: 2,
            name: '약세장',
            mdd_threshold: -19,
            vix_threshold: 30,
            target_stock_ratio: 90,
          },
          {
            stage: 3,
            name: '패닉/위기',
            mdd_threshold: -29,
            vix_threshold: 40,
            target_stock_ratio: 95,
          },
        ],
      });
    });

    // 저장 후 Raw TOML 탭으로 전환 시 서버 응답의 최신 raw_toml이 반영됨
    fireEvent.click(screen.getByRole('tab', { name: /Raw TOML 편집/i }));
    expect(screen.getByRole('textbox', { name: /raw toml/i }).value).toContain('check_time = "08:15"');
  });

  it('동적 리밸런싱 알림 422 검증 실패 시 오류 배너를 표시한다', async () => {
    installSettingsRoutes({
      'PUT /api/v1/system/settings': {
        status: 422,
        body: { detail: 'check_time은 HH:MM(00:00~23:59) 형식이어야 합니다.' },
      },
    });

    renderWithProviders(<SystemSettingsPage />);

    const checkTimeInput = await screen.findByLabelText(/검사 시각/i);
    fireEvent.change(checkTimeInput, { target: { value: '25:00' } });
    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    expect(
      await screen.findByText(/check_time은 HH:MM\(00:00~23:59\) 형식이어야 합니다\./i)
    ).toBeInTheDocument();
  });

  it('동적 리밸런싱 알림 숫자 입력란을 비우면 0이 아니라 null을 전송한다', async () => {
    installSettingsRoutes();
    renderWithProviders(<SystemSettingsPage />);

    const recoveryMddInput = await screen.findByLabelText(/환원 MDD 기준/i);
    const stage1RatioInput = screen.getByLabelText(/1단계 목표 주식 비중/i);
    fireEvent.change(recoveryMddInput, { target: { value: '' } });
    fireEvent.change(stage1RatioInput, { target: { value: '' } });

    fireEvent.click(screen.getAllByRole('button', { name: /^설정 저장$/i })[0]);

    await waitFor(() => {
      const putReq = fakeHttp.requests.find(
        (r) => r.method === 'PUT' && r.pathname === '/api/v1/system/settings'
      );
      expect(putReq).toBeDefined();
      expect(putReq.body.settings.rebalancing_alert.recovery_mdd_threshold).toBeNull();
      expect(putReq.body.settings.rebalancing_alert.stages[0].target_stock_ratio).toBeNull();
    });
  });
});
