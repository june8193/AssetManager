import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import MobileSettingsPage from './MobileSettingsPage';
import { AuthProvider } from '../../contexts/AuthContext';
import { MaskingProvider } from '../../contexts/MaskingContext';
import { MobileHeaderProvider } from '../../contexts/MobileHeaderContext';
import { PwaUpdateProvider } from '../../contexts/PwaUpdateContext';
import { createPwaUpdateController } from '../../services/pwaUpdateController';
import { installFakeFetch } from '../../test/fakeHttp';
import { renderWithProviders } from '../../test/renderWithProviders';
import { makeTaskStatus } from '../../test/fixtures';

describe('MobileSettingsPage', () => {
  let fakeHttp;

  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('설정 페이지의 주요 섹션(개인정보 보호, 서버 상태, 앱 정보)이 렌더링되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<MobileSettingsPage />);

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/v1/system/tasks/status')).toBe(true);
    });

    expect(screen.getByText('개인정보 보호')).toBeInTheDocument();
    expect(screen.getByText('서버 연결 상태')).toBeInTheDocument();
    expect(screen.getByText('앱 정보')).toBeInTheDocument();
  });

  it('마스킹 스위치를 클릭하면 마스킹 상태가 토글되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<MobileSettingsPage />, { isMaskedInitial: false });

    await waitFor(() => {
      expect(fakeHttp.requests.length).toBeGreaterThan(0);
    });

    const maskingToggle = screen.getByRole('switch', { name: /자산 금액 마스킹/i });
    expect(maskingToggle).toHaveAttribute('aria-checked', 'false');

    fireEvent.click(maskingToggle);
    expect(maskingToggle).toHaveAttribute('aria-checked', 'true');
    expect(localStorage.getItem('isMasked')).toBe('true');

    fireEvent.click(maskingToggle);
    expect(maskingToggle).toHaveAttribute('aria-checked', 'false');
    expect(localStorage.getItem('isMasked')).toBe('false');
  });

  it('서버 상태 카드에서 헬스체크 및 응답 시간(ms)이 표시되고 재확인 버튼 클릭 시 갱신되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<MobileSettingsPage />);

    await waitFor(() => {
      expect(screen.getByText(/정상 연결/i)).toBeInTheDocument();
    });

    const recheckBtn = screen.getByRole('button', { name: /연결 상태 재확인/i });
    fireEvent.click(recheckBtn);

    await waitFor(() => {
      expect(fakeHttp.requests.filter((r) => r.pathname === '/api/v1/system/tasks/status')).toHaveLength(2);
    });
  });

  it('앱 정보 섹션에 개인정보처리방침과 서비스 약관 링크가 렌더링되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<MobileSettingsPage />);

    await waitFor(() => {
      expect(fakeHttp.requests.length).toBeGreaterThan(0);
    });

    expect(screen.getByRole('link', { name: '개인정보처리방침' })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: '서비스 약관' })).toHaveAttribute('href', '/terms');
  });

  it.each(['admin', 'viewer'])(
    '%s 역할 모두 앱 정보 카드의 업데이트 내역 행을 탭하면 /m/changelog로 이동한다',
    async (role) => {
      fakeHttp = installFakeFetch({
        'GET /api/auth/me': {
          authenticated: true,
          email: `${role}@example.com`,
          role,
        },
        'GET /api/v1/system/tasks/status': makeTaskStatus(),
        'GET /api/health': { status: 'ok' },
      });

      render(
        <MemoryRouter initialEntries={['/m/settings']}>
          <AuthProvider>
            <MaskingProvider>
              <MobileHeaderProvider>
                <PwaUpdateProvider>
                  <Routes>
                    <Route path="/m/settings" element={<MobileSettingsPage />} />
                    <Route path="/m/changelog" element={<div>모바일 업데이트 내역 페이지</div>} />
                  </Routes>
                </PwaUpdateProvider>
              </MobileHeaderProvider>
            </MaskingProvider>
          </AuthProvider>
        </MemoryRouter>
      );

      const changelogLink = await screen.findByRole('link', { name: /업데이트 내역/i });
      expect(changelogLink).toHaveAttribute('href', '/m/changelog');

      fireEvent.click(changelogLink);

      expect(screen.getByText('모바일 업데이트 내역 페이지')).toBeInTheDocument();
    }
  );

  it.each(['admin', 'viewer'])(
    '%s 역할 모두 앱 정보 카드의 업데이트 내역 바로 아래에 사용법 안내(/guide) 정적 링크 행이 노출된다',
    async (role) => {
      fakeHttp = installFakeFetch({
        'GET /api/auth/me': {
          authenticated: true,
          email: `${role}@example.com`,
          role,
        },
        'GET /api/v1/system/tasks/status': makeTaskStatus(),
        'GET /api/health': { status: 'ok' },
        'GET /api/oauth/connections': [],
      });

      render(
        <MemoryRouter initialEntries={['/m/settings']}>
          <AuthProvider>
            <MaskingProvider>
              <MobileHeaderProvider>
                <PwaUpdateProvider>
                  <Routes>
                    <Route path="/m/settings" element={<MobileSettingsPage />} />
                  </Routes>
                </PwaUpdateProvider>
              </MobileHeaderProvider>
            </MaskingProvider>
          </AuthProvider>
        </MemoryRouter>
      );

      const changelogLink = await screen.findByRole('link', { name: /업데이트 내역/i });
      const guideLink = screen.getByRole('link', { name: /사용법 안내/i });
      expect(guideLink).toHaveAttribute('href', '/guide');
      expect(guideLink).not.toHaveAttribute('data-discover');
      expect(changelogLink.nextElementSibling).toBe(guideLink);
      await screen.findByText('연결된 OAuth 앱이 없습니다.');
    }
  );

  it('앱 정보 섹션에 현재 앱 버전과 함께 업데이트 확인 버튼이 제공되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /version.json': { version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' },
    });

    const controller = createPwaUpdateController({
      isDev: false,
      currentBuildInfo: { version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' },
      registerSW: async () => async () => {},
    });

    renderWithProviders(<MobileSettingsPage />, { pwaController: controller });

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/v1/system/tasks/status')).toBe(true);
    });

    expect(screen.getByText('v1.2.3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /업데이트 확인/i })).toBeInTheDocument();
  });

  it('업데이트 확인 클릭 시 쓰로틀을 우회하여 즉시 확인하고, 확인 중 및 최신 버전입니다 피드백을 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    let currentTime = 1000;
    const swUpdateMock = vi.fn().mockResolvedValue(undefined);
    let resolveVersionFetch;
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' }),
      })
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveVersionFetch = resolve;
          }),
      );

    const controller = createPwaUpdateController({
      isDev: false,
      currentBuildInfo: { version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' },
      fetchFn: fetchMock,
      now: () => currentTime,
      throttleMs: 45_000,
      registerSW: async ({ onRegisteredSW }) => {
        onRegisteredSW?.('/sw.js', { update: swUpdateMock });
        return async () => {};
      },
    });

    renderWithProviders(<MobileSettingsPage />, { pwaController: controller });

    // 자동 트리거 1회 발생 후 쓰로틀 윈도우(5초 경과 < 45초) 내 상태 시뮬레이션
    await act(async () => {
      await controller.checkForUpdate({ manual: false, reason: 'focus' });
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(swUpdateMock).toHaveBeenCalledTimes(1);

    currentTime += 5_000;

    // 수동 버튼 클릭 시 쓰로틀을 우회하여 2번째 확인이 즉시 시작되어야 함
    const checkBtn = screen.getByRole('button', { name: /업데이트 확인/i });
    fireEvent.click(checkBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(swUpdateMock).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByRole('button', { name: /확인 중/i })).toBeDisabled();

    // 응답 완료 후 '최신 버전입니다' 피드백 표시
    await act(async () => {
      resolveVersionFetch({
        ok: true,
        json: async () => ({ version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' }),
      });
    });

    await waitFor(() => {
      expect(screen.getByText('최신 버전입니다')).toBeInTheDocument();
    });
  });

  it('새 버전이 감지되면 상태 피드백과 지금 업데이트 버튼을 표시하고, 실행 시 SW 활성화·캐시 정리·새로고침·진단 로그를 수행한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /version.json': { version: '1.3.0', buildId: 'build-2', builtAt: '2026-12-19T01:00:00Z' },
    });

    const updateServiceWorkerMock = vi.fn().mockResolvedValue(undefined);
    const cacheDeleteMock = vi.fn().mockResolvedValue(true);
    const cachesMock = {
      keys: vi.fn().mockResolvedValue(['workbox-precache-v2', 'google-fonts-stylesheets']),
      delete: cacheDeleteMock,
    };
    const reloadMock = vi.fn();
    const loggerMock = { info: vi.fn(), warn: vi.fn(), error: vi.fn() };

    const controller = createPwaUpdateController({
      isDev: false,
      currentBuildInfo: { version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' },
      registerSW: async () => updateServiceWorkerMock,
      cachesObj: cachesMock,
      windowObj: {
        location: { pathname: '/m/settings', reload: reloadMock },
        navigator: { onLine: true },
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      },
      logger: loggerMock,
    });

    renderWithProviders(<MobileSettingsPage />, { pwaController: controller });

    fireEvent.click(screen.getByRole('button', { name: /업데이트 확인/i }));

    await waitFor(() => {
      expect(screen.getByText(/새 버전이 있습니다/i)).toBeInTheDocument();
    });

    const applyBtn = screen.getByRole('button', { name: /지금 업데이트/i });
    fireEvent.click(applyBtn);

    await waitFor(() => {
      expect(updateServiceWorkerMock).toHaveBeenCalledWith(true);
      expect(cacheDeleteMock).toHaveBeenCalledWith('workbox-precache-v2');
      expect(cacheDeleteMock).not.toHaveBeenCalledWith('google-fonts-stylesheets');
      expect(reloadMock).toHaveBeenCalledTimes(1);
    });

    expect(loggerMock.info).toHaveBeenCalledWith(
      'pwa_update',
      'manual_update_applied',
      'buildId=build-2',
    );
  });

  it('수동 업데이트 확인 중 네트워크 또는 서버 오류가 발생하면 업데이트 확인 실패 피드백을 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /version.json': { status: 500, body: { detail: 'error' } },
    });

    const controller = createPwaUpdateController({
      isDev: false,
      currentBuildInfo: { version: '1.2.3', buildId: 'build-1', builtAt: '2026-12-19T00:00:00Z' },
      registerSW: async () => async () => {},
      logger: { info: vi.fn(), warn: vi.fn(), error: vi.fn() },
    });

    renderWithProviders(<MobileSettingsPage />, { pwaController: controller });

    fireEvent.click(screen.getByRole('button', { name: /업데이트 확인/i }));

    await waitFor(() => {
      expect(screen.getByText('업데이트 확인 실패')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /업데이트 확인/i })).toBeEnabled();
  });

  it.each(['admin', 'viewer'])(
    '%s 역할로 본인 OAuth 연결 목록(last_used_at)을 조회하고 연결 해제를 수행한다',
    async (role) => {
      window.confirm = vi.fn(() => true);
      let connections = [
        {
          id: 21,
          client_id: 'dcr-client-21',
          client_name: 'Gemini App',
          is_dynamic: true,
          user_email: `${role}@example.com`,
          scope: 'mcp',
          created_at: '2026-12-20T09:00:00',
          last_used_at: '2026-12-21T11:20:00',
          revoked_at: null,
          is_revoked: false,
        },
        {
          id: 22,
          client_id: 'dcr-client-22',
          client_name: 'Legacy App',
          is_dynamic: true,
          user_email: `${role}@example.com`,
          scope: 'mcp',
          created_at: '2026-12-18T09:00:00',
          last_used_at: null,
          revoked_at: '2026-12-19T09:00:00',
          is_revoked: true,
        },
      ];

      fakeHttp = installFakeFetch({
        'GET /api/auth/me': {
          authenticated: true,
          email: `${role}@example.com`,
          role,
        },
        'GET /api/v1/system/tasks/status': makeTaskStatus(),
        'GET /api/health': { status: 'ok' },
        'GET /api/oauth/connections': () => connections,
        'DELETE /api/oauth/connections/21': () => {
          connections = connections.map((c) =>
            c.id === 21 ? { ...c, is_revoked: true, revoked_at: '2026-12-21T15:00:00' } : c
          );
          return { status: 'revoked', id: 21 };
        },
      });

      renderWithProviders(<MobileSettingsPage />);

      expect(await screen.findByText('Gemini App')).toBeInTheDocument();
      expect(screen.getByText('Legacy App')).toBeInTheDocument();
      expect(screen.getByText(/사용 기록 없음/)).toBeInTheDocument();

      const revokeBtn = screen.getByRole('button', { name: /Gemini App 연결 해제/i });
      fireEvent.click(revokeBtn);

      expect(window.confirm).toHaveBeenCalled();
      await waitFor(() => {
        expect(
          fakeHttp.requests.some(
            (r) => r.method === 'DELETE' && r.pathname === '/api/oauth/connections/21'
          )
        ).toBe(true);
      });

      await waitFor(() => {
        expect(screen.queryByRole('button', { name: /Gemini App 연결 해제/i })).not.toBeInTheDocument();
      });
    }
  );

  it('본인 OAuth 연결이 없거나 조회 실패 시 빈 상태 및 오류 메시지를 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /api/oauth/connections': [],
    });

    const { unmount } = renderWithProviders(<MobileSettingsPage />);
    expect(await screen.findByText('연결된 OAuth 앱이 없습니다.')).toBeInTheDocument();
    unmount();

    fakeHttp.restore();
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
      'GET /api/oauth/connections': { status: 500, body: { detail: 'OAuth 연결 조회 실패' } },
    });

    renderWithProviders(<MobileSettingsPage />);
    expect(await screen.findByText(/OAuth 연결 조회 실패/)).toBeInTheDocument();
  });
});
