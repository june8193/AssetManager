import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import ErrorBoundary from './ErrorBoundary';
import { clientLogger } from '../services/clientLogger';

function Bomb({ shouldThrow }) {
  if (shouldThrow) {
    throw new Error('렌더링 크래시 테스트 오류');
  }
  return <div>정상 화면</div>;
}

describe('ErrorBoundary', () => {
  let consoleErrorSpy;
  let loggerErrorSpy;
  let loggerFlushSpy;

  beforeEach(() => {
    consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    loggerErrorSpy = vi.spyOn(clientLogger, 'error').mockImplementation(() => {});
    loggerFlushSpy = vi.spyOn(clientLogger, 'flush').mockResolvedValue(undefined);
  });

  afterEach(() => {
    consoleErrorSpy.mockRestore();
    loggerErrorSpy.mockRestore();
    loggerFlushSpy.mockRestore();
  });

  it('오류가 없으면 자식 컴포넌트를 정상 렌더링한다', () => {
    render(
      <ErrorBoundary>
        <Bomb shouldThrow={false} />
      </ErrorBoundary>,
    );

    expect(screen.getByText('정상 화면')).toBeInTheDocument();
    expect(loggerErrorSpy).not.toHaveBeenCalled();
  });

  it('렌더링 크래시 발생 시 clientLogger로 즉시 전송하고 새로고침/복구 폴백 UI를 표시한다', () => {
    render(
      <ErrorBoundary>
        <Bomb shouldThrow={true} />
      </ErrorBoundary>,
    );

    expect(screen.getByText(/화면을 표시하는 중 오류가 발생했습니다/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /새로고침/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /다시 시도/i })).toBeInTheDocument();

    const alertEl = screen.getByRole('alert');
    expect(alertEl).toHaveClass('min-h-dvh');
    expect(alertEl).not.toHaveClass('min-h-screen');

    expect(loggerErrorSpy).toHaveBeenCalledWith(
      'react_error_boundary',
      '렌더링 크래시 테스트 오류',
      expect.stringContaining('렌더링 크래시 테스트 오류'),
    );
    expect(loggerFlushSpy).toHaveBeenCalledTimes(1);
  });

  it('다시 시도 버튼 클릭 시 에러 상태를 초기화해 복구를 시도한다', () => {
    let shouldThrow = true;
    function DynamicBomb() {
      if (shouldThrow) {
        throw new Error('일시적 렌더링 오류');
      }
      return <div>복구된 화면</div>;
    }

    render(
      <ErrorBoundary>
        <DynamicBomb />
      </ErrorBoundary>,
    );

    expect(screen.getByText(/화면을 표시하는 중 오류가 발생했습니다/i)).toBeInTheDocument();

    shouldThrow = false;
    fireEvent.click(screen.getByRole('button', { name: /다시 시도/i }));

    expect(screen.getByText('복구된 화면')).toBeInTheDocument();
  });
});
