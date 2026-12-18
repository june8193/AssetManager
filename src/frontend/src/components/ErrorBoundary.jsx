import { Component } from 'react';
import { AlertTriangle, RefreshCw, RotateCcw } from 'lucide-react';
import { clientLogger } from '../services/clientLogger';

/**
 * React 렌더링 트리 최상위에서 예기치 않은 렌더링 크래시를 포착하여
 * 서버 로거로 즉시 전송하고 사용자에게 복구 UI를 제공하는 ErrorBoundary 컴포넌트입니다.
 */
class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = {
      hasError: false,
      errorMessage: '',
    };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || '알 수 없는 렌더링 오류',
    };
  }

  componentDidCatch(error, errorInfo) {
    const message = error?.message || 'React 렌더링 크래시';
    const stackPart = error?.stack || '';
    const componentStackPart = errorInfo?.componentStack ? `\nComponentStack:${errorInfo.componentStack}` : '';
    const detail = `${stackPart}${componentStackPart}`.trim() || message;

    clientLogger.error('react_error_boundary', message, detail);
    void clientLogger.flush({ keepalive: true });
  }

  handleRetry = () => {
    this.setState({ hasError: false, errorMessage: '' });
  };

  handleReload = () => {
    if (typeof window !== 'undefined' && typeof window.location?.reload === 'function') {
      window.location.reload();
    }
  };

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="min-h-screen flex items-center justify-center bg-slate-50 p-6 text-slate-900"
        >
          <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4 text-center">
            <div className="mx-auto w-12 h-12 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center">
              <AlertTriangle size={24} />
            </div>
            <div className="space-y-1.5">
              <h1 className="text-lg font-semibold text-slate-900">
                화면을 표시하는 중 오류가 발생했습니다
              </h1>
              <p className="text-sm text-slate-600">
                오류 내용은 진단을 위해 자동 기록되었습니다. 다시 시도하거나 페이지를 새로고침해 주세요.
              </p>
              {this.state.errorMessage && (
                <p className="text-xs text-slate-400 break-words pt-1">
                  {this.state.errorMessage}
                </p>
              )}
            </div>
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                type="button"
                onClick={this.handleRetry}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-sm font-medium hover:bg-slate-50 transition-colors"
              >
                <RotateCcw size={16} />
                다시 시도
              </button>
              <button
                type="button"
                onClick={this.handleReload}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 transition-colors"
              >
                <RefreshCw size={16} />
                새로고침
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
