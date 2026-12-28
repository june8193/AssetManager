import '@testing-library/jest-dom';
import { afterEach, vi } from 'vitest';
import { MockResponsiveContainer } from './rechartsStub';
import { installHappyDomPopoverStub } from './popoverStub';
import { clientLogger } from '../services/clientLogger';

// happy-dom + motion-dom 애니메이션 취소 AbortError Unhandled Rejection 방지
if (typeof process !== 'undefined') {
  process.on('unhandledRejection', (reason) => {
    if (reason && (reason.name === 'AbortError' || (typeof reason.message === 'string' && reason.message.includes('The animation was canceled')))) {
      return;
    }
  });
}

if (typeof window !== 'undefined') {
  window.addEventListener('unhandledrejection', (event) => {
    if (event.reason && (event.reason.name === 'AbortError' || (typeof event.reason.message === 'string' && event.reason.message.includes('The animation was canceled')))) {
      event.preventDefault();
    }
  });

  window.alert = vi.fn();
  window.confirm = vi.fn(() => true);
  window.prompt = vi.fn();
  window.scrollTo = vi.fn();

  // ResizeObserver mock
  window.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };

  // matchMedia mock
  window.matchMedia = window.matchMedia || function() {
    return {
      matches: false,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    };
  };

  // SVGElement.getBBox polyfill (Recharts 라벨/축 계산 오류 방지)
  if (window.SVGElement && !window.SVGElement.prototype.getBBox) {
    window.SVGElement.prototype.getBBox = () => ({
      x: 0,
      y: 0,
      width: 0,
      height: 0,
    });
  }

  installHappyDomPopoverStub(window, afterEach);
}

// Recharts ResponsiveContainer 전역 모킹 (크기 계산 경고 방지 및 고속 렌더링)
vi.mock('recharts', async (importOriginal) => {
  const original = await importOriginal();
  return {
    ...original,
    ResponsiveContainer: MockResponsiveContainer,
  };
});

if (typeof window !== 'undefined') {
  const localStorageMock = (() => {
    let store = {};
    return {
      getItem: (key) => store[key] || null,
      setItem: (key, value) => { store[key] = String(value); },
      clear: () => { store = {}; },
      removeItem: (key) => { delete store[key]; }
    };
  })();

  Object.defineProperty(window, 'localStorage', {
    value: localStorageMock,
    writable: true
  });

  afterEach(() => {
    window.localStorage.clear();
    clientLogger.destroy();
  });
}
