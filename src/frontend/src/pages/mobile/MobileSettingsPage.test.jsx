import React from 'react';
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import MobileSettingsPage from './MobileSettingsPage';
import { AuthProvider } from '../../contexts/AuthContext';
import { MaskingProvider } from '../../contexts/MaskingContext';
import { MobileHeaderProvider } from '../../contexts/MobileHeaderContext';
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
                <Routes>
                  <Route path="/m/settings" element={<MobileSettingsPage />} />
                  <Route path="/m/changelog" element={<div>모바일 업데이트 내역 페이지</div>} />
                </Routes>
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
});
