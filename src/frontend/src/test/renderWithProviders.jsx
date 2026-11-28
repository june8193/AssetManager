import React from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MaskingProvider } from '../contexts/MaskingContext';
import { MobileHeaderProvider } from '../contexts/MobileHeaderContext';

/**
 * Router, MaskingProvider, MobileHeaderProvider를 한 번에 감싸 렌더링하는 공통 테스트 헬퍼.
 *
 * @param {React.ReactElement} ui - 렌더링할 React 엘리먼트
 * @param {Object} [options]
 * @param {string} [options.route='/'] - 초기 라우트 경로
 * @param {string[]} [options.initialEntries] - MemoryRouter initialEntries
 * @param {boolean} [options.isMaskedInitial] - 마스킹 초기 상태 강제 설정 여부
 * @param {boolean} [options.withMobileHeader=true] - MobileHeaderProvider 포함 여부
 * @returns {ReturnType<typeof render>}
 */
export function renderWithProviders(
  ui,
  {
    route = '/',
    initialEntries,
    isMaskedInitial,
    withMobileHeader = true,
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
      <MaskingProvider>{content}</MaskingProvider>
    </MemoryRouter>,
    renderOptions
  );
}
