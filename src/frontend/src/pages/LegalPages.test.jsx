import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import PrivacyPolicyPage from './PrivacyPolicyPage';
import TermsOfServicePage from './TermsOfServicePage';
import { AuthProvider } from '../contexts/AuthContext';

describe('LegalPages (개인정보처리방침 및 서비스 약관)', () => {
  const originalFetch = globalThis.fetch;

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  const mockAuthFetch = (authenticated) => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      text: async () =>
        JSON.stringify(
          authenticated
            ? {
                authenticated: true,
                email: 'admin@example.com',
                role: 'admin',
                auth_method: 'session',
              }
            : { authenticated: false }
        ),
    });
  };

  it('PrivacyPolicyPage는 개인정보처리방침 핵심 항목과 문의처·전환 링크를 렌더링한다', async () => {
    mockAuthFetch(false);

    render(
      <MemoryRouter initialEntries={['/privacy']}>
        <AuthProvider>
          <PrivacyPolicyPage />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { level: 1, name: '개인정보처리방침' })).toBeInTheDocument();
    expect(screen.getAllByText(/openid/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/email/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/profile/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/HttpOnly/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/180일/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Google API Services User Data Policy/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Limited Use/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/june8193@gmail\.com/).length).toBeGreaterThan(0);

    const termsLink = screen.getByRole('link', { name: '서비스 약관' });
    expect(termsLink).toHaveAttribute('href', '/terms');

    await waitFor(() => {
      const backLink = screen.getByRole('link', { name: '로그인 화면으로 돌아가기' });
      expect(backLink).toHaveAttribute('href', '/');
    });
  });

  it('TermsOfServicePage는 서비스 약관 핵심 항목과 면책 조항·전환 링크를 렌더링한다', async () => {
    mockAuthFetch(false);

    render(
      <MemoryRouter initialEntries={['/terms']}>
        <AuthProvider>
          <TermsOfServicePage />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { level: 1, name: '서비스 약관' })).toBeInTheDocument();
    expect(screen.getAllByText(/화이트리스트/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/투자 자문/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/면책/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/june8193@gmail\.com/).length).toBeGreaterThan(0);

    const privacyLink = screen.getByRole('link', { name: '개인정보처리방침' });
    expect(privacyLink).toHaveAttribute('href', '/privacy');

    await waitFor(() => {
      const backLink = screen.getByRole('link', { name: '로그인 화면으로 돌아가기' });
      expect(backLink).toHaveAttribute('href', '/');
    });
  });

  it('인증된 상태에서는 상단 복귀 버튼 문구가 "대시보드로 돌아가기"로 표시된다', async () => {
    mockAuthFetch(true);

    render(
      <MemoryRouter initialEntries={['/privacy']}>
        <AuthProvider>
          <PrivacyPolicyPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      const backLink = screen.getByRole('link', { name: '대시보드로 돌아가기' });
      expect(backLink).toHaveAttribute('href', '/');
    });
  });
});
