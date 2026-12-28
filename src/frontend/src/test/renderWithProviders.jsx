import React from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MaskingProvider } from '../contexts/MaskingContext';
import { MobileHeaderProvider } from '../contexts/MobileHeaderContext';
import { PwaUpdateProvider } from '../contexts/PwaUpdateContext';
import { ToastProvider } from '../contexts/ToastContext';
import { ConfirmProvider } from '../contexts/ConfirmContext';

/**
 * Router, PwaUpdateProvider, ToastProvider, ConfirmProvider, MaskingProvider, MobileHeaderProvider를 한 번에 감싸 렌더링하는 공통 테스트 헬퍼.
 *
 * @param {React.ReactElement} ui - 렌더링할 React 엘리먼트
 * @param {Object} [options]
 * @param {string} [options.route='/'] - 초기 라우트 경로
 * @param {string[]} [options.initialEntries] - MemoryRouter initialEntries
 * @param {boolean} [options.isMaskedInitial] - 마스킹 초기 상태 강제 설정 여부
 * @param {boolean} [options.withMobileHeader=true] - MobileHeaderProvider 포함 여부
 * @param {object} [options.pwaController] - 테스트용 PWA 업데이트 컨트롤러
 * @returns {ReturnType<typeof render>}
 */
export function renderWithProviders(
  ui,
  {
    route = '/',
    initialEntries,
    isMaskedInitial,
    withMobileHeader = true,
    pwaController = null,
    ...renderOptions
  } = {}
) {
  if (typeof isMaskedInitial === 'boolean' && typeof localStorage !== 'undefined') {
    localStorage.setItem('isMasked', String(isMaskedInitial));
  }

  const content = withMobileHeader ? (
    <MobileHeaderProvider>{ui}</MobileHeaderProvider>
  ) : (
    ui
  );

  return render(
    <MemoryRouter initialEntries={initialEntries || [route]}>
      <PwaUpdateProvider controller={pwaController}>
        <ToastProvider>
          <ConfirmProvider>
            <MaskingProvider>{content}</MaskingProvider>
          </ConfirmProvider>
        </ToastProvider>
      </PwaUpdateProvider>
    </MemoryRouter>,
    renderOptions
  );
}
