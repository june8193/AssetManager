import { Activity, AlertCircle, HelpCircle } from 'lucide-react';
import { API_BASE_URL } from '../../config';
import { useAuth } from '../../contexts/AuthContext';
import LegalLinks from '../legal/LegalLinks';

/**
 * Google OAuth 로그인 시작 URL을 생성합니다.
 * @returns {string}
 */
function buildGoogleLoginUrl() {
  const base = (API_BASE_URL || '').replace(/\/+$/, '');
  if (base.endsWith('/api')) {
    return `${base}/auth/google/login`;
  }
  return `${base}/api/auth/google/login`;
}

/**
 * 데스크톱·모바일 공통 로그인 게이트 화면
 */
export default function LoginPage() {
  const { authError } = useAuth();
  const loginUrl = buildGoogleLoginUrl();

  return (
    <div className="min-h-dvh flex items-center justify-center bg-slate-50 px-4 py-8">
      <div className="w-full max-w-sm bg-white border border-slate-200 rounded-2xl shadow-sm p-6 sm:p-8 space-y-6">
        <div className="flex flex-col items-center text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-blue-50 flex items-center justify-center text-blue-600">
            <Activity size={28} />
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">AssetManager</h1>
          <p className="text-sm text-slate-500">
            허용된 Google 계정으로 로그인하여 자산 현황을 안전하게 확인하세요.
          </p>
        </div>

        {authError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs leading-relaxed"
          >
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{authError}</span>
          </div>
        )}

        <a
          href={loginUrl}
          className="w-full flex items-center justify-center gap-3 px-4 py-3 rounded-xl bg-slate-900 hover:bg-slate-800 active:scale-[0.99] text-white text-sm font-semibold transition-all shadow-xs"
        >
          <span>Google 계정으로 로그인</span>
        </a>

        <p className="text-[11px] text-center text-slate-400">
          화이트리스트에 등록된 계정만 접근할 수 있습니다.
        </p>

        <div className="pt-2 border-t border-slate-100 space-y-2">
          <div className="flex items-center justify-center">
            <a
              href="/guide"
              className="inline-flex items-center gap-1.5 rounded text-xs font-medium text-slate-600 underline-offset-2 transition-colors hover:text-blue-600 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
            >
              <HelpCircle size={14} className="shrink-0" aria-hidden="true" />
              <span>사용법 안내</span>
            </a>
          </div>
          <LegalLinks
            className="flex items-center justify-center gap-3 text-[11px] text-slate-400"
            linkClassName="hover:text-slate-600 underline-offset-2 hover:underline transition-colors"
          />
        </div>
      </div>
    </div>
  );
}
