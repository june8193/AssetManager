import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../../contexts/AuthContext';
import { MaskingProvider } from '../../contexts/MaskingContext';
import { ToastProvider } from '../../contexts/ToastContext';
import { ConfirmProvider } from '../../contexts/ConfirmContext';
import DashboardPage from '../../pages/DashboardPage';
import ExpensesPage from '../../pages/ExpensesPage';
import RatioCheckPage from '../../pages/RatioCheckPage';
import MobileLayout from '../mobile/MobileLayout';
import MobileDashboardPage from '../../pages/mobile/MobileDashboardPage';
import MobileAssetsPage from '../../pages/mobile/MobileAssetsPage';
import DynamicPresetToolbar from '../simulation/DynamicPresetToolbar';
import {
  makeDashboardSummary,
  makeYearlyStats,
  makeMonthlyStats,
  makeDailyStats,
  makeDashboardSnapshots,
  makeRatioTargets,
  makeRatioHierarchy,
} from '../../test/fixtures';

function jsonResponse(payload) {
  return {
    ok: true,
    status: 200,
    headers: new Headers({ 'content-type': 'application/json' }),
    text: async () => JSON.stringify(payload),
  };
}

describe('Viewer 역할 화면 내 쓰기/편집/삭제 버튼 숨김', () => {
  beforeEach(() => {
    localStorage.clear();
    globalThis.fetch = vi.fn(async (url) => {
      const urlStr = String(url);
      if (urlStr.includes('/api/auth/me')) {
        return jsonResponse({
          authenticated: true,
          email: 'viewer@example.com',
          name: '가족 뷰어',
          role: 'viewer',
          auth_method: 'session',
          dev_role_switcher_enabled: false,
        });
      }
      if (urlStr.includes('/api/dashboard/summary')) return jsonResponse(makeDashboardSummary());
      if (urlStr.includes('/api/dashboard/yearly')) return jsonResponse(makeYearlyStats());
      if (urlStr.includes('/api/dashboard/monthly')) return jsonResponse(makeMonthlyStats());
      if (urlStr.includes('/api/dashboard/daily')) return jsonResponse(makeDailyStats());
      if (urlStr.includes('/api/dashboard/snapshots')) return jsonResponse(makeDashboardSnapshots());
      if (urlStr.includes('/api/expenses/summary')) {
        return jsonResponse({
          total_amount: 50000,
          by_category: [],
          by_payment_method: [],
          monthly_trend: [],
        });
      }
      if (urlStr.includes('/api/expenses/categories')) return jsonResponse([{ id: 1, name: '식비' }]);
      if (urlStr.includes('/api/expenses/payment-methods')) return jsonResponse([]);
      if (urlStr.includes('/api/expenses')) {
        return jsonResponse([
          {
            id: 1,
            transaction_date: '2026-01-10T12:00:00',
            merchant: '테스트가맹점',
            payment_method_alias: '신한카드',
            owner: '장준',
            amount: 15000,
            category_id: 1,
            is_excluded: false,
          },
        ]);
      }
      if (urlStr.includes('/api/ratios/targets')) return jsonResponse(makeRatioTargets());
      if (urlStr.includes('/api/ratios/hierarchy')) return jsonResponse(makeRatioHierarchy());
      return jsonResponse([]);
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('DashboardPage에서 Viewer일 때 실시간 시세 새로고침 버튼을 숨긴다', async () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>
            <MaskingProvider>
              <DashboardPage />
            </MaskingProvider>
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText('총 평가 자산')).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /실시간 시세 새로고침/i })).not.toBeInTheDocument();
  });

  it('ExpensesPage에서 Viewer일 때 업로드/관리/삭제 버튼과 편집 컨트롤을 숨긴다', async () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>
            <ConfirmProvider>
              <MaskingProvider>
                <ExpensesPage />
              </MaskingProvider>
            </ConfirmProvider>
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText('테스트가맹점')).toBeInTheDocument();
    });

    expect(screen.queryByRole('button', { name: /명세서 업로드/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /결제수단 관리/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /카테고리 관리/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /자동분류 규칙/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /현재 조건 전체 삭제/i })).not.toBeInTheDocument();
    expect(screen.queryByTestId('select-all-header')).not.toBeInTheDocument();
    expect(screen.queryByTestId('select-row-1')).not.toBeInTheDocument();
    expect(screen.queryByTitle('삭제')).not.toBeInTheDocument();
  });

  it('RatioCheckPage에서 Viewer일 때 목표 비중 저장 버튼을 숨긴다', async () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>
            <MaskingProvider>
              <RatioCheckPage />
            </MaskingProvider>
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/자산 비중 점검/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /전체 보기/i })).toBeInTheDocument();
    });

    expect(screen.queryByRole('button', { name: /목표 비중 저장/i })).not.toBeInTheDocument();
  });

  it('DynamicPresetToolbar에서 readOnly=true일 때 프리셋 저장/수정/삭제 버튼을 숨긴다', () => {
    render(
      <DynamicPresetToolbar
        presets={[{ id: 1, name: '기본 전략', is_default: true }]}
        selectedPresetId={1}
        readOnly
      />,
    );

    expect(screen.getByLabelText('전략 프리셋 선택')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /현재 설정 프리셋 저장/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /현재 프리셋 수정/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /현재 프리셋 삭제/i })).not.toBeInTheDocument();
  });

  it('모바일 대시보드 및 자산 화면에서 Viewer일 때 상단 시세 새로고침 버튼을 숨긴다', async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={['/m/dashboard']}>
        <AuthProvider>
          <MaskingProvider>
            <MobileLayout>
              <MobileDashboardPage />
            </MobileLayout>
          </MaskingProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: '새로고침' })).not.toBeInTheDocument();
    });

    unmount();

    render(
      <MemoryRouter initialEntries={['/m/assets']}>
        <AuthProvider>
          <MaskingProvider>
            <MobileLayout>
              <MobileAssetsPage />
            </MobileLayout>
          </MaskingProvider>
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: '계좌별 자산' })).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: '새로고침' })).not.toBeInTheDocument();
    });
  });
});
