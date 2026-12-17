import { Link } from 'react-router-dom';
import { Activity, ArrowLeft } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import {
  LEGAL_CONTACT_EMAIL,
  LEGAL_DOCUMENTS,
  LEGAL_EFFECTIVE_DATE,
} from './LegalLinks';

/**
 * 개인정보처리방침 및 서비스 약관 공통 레이아웃 컴포넌트입니다.
 * 인증 상태와 무관하게 즉시 렌더링되며, 데스크톱·모바일 공통 반응형 문서 UI를 제공합니다.
 */
export default function LegalPageLayout({
  title,
  subtitle,
  effectiveDate = LEGAL_EFFECTIVE_DATE,
  currentPath,
  children,
}) {
  const { status } = useAuth();
  const isAuthenticated = status === 'authenticated';
  const backLabel = isAuthenticated ? '대시보드로 돌아가기' : '로그인 화면으로 돌아가기';

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      <header className="bg-white border-b border-slate-200 sticky top-0 z-10">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <Link
            to="/"
            className="flex items-center gap-2 text-slate-900 hover:opacity-80 transition-opacity"
          >
            <Activity className="text-blue-600 flex-shrink-0" size={20} />
            <span className="text-base font-bold tracking-tight">AssetManager</span>
          </Link>

          <Link
            to="/"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            <ArrowLeft size={14} />
            <span>{backLabel}</span>
          </Link>
        </div>
      </header>

      <main className="flex-1 w-full max-w-3xl mx-auto px-4 sm:px-6 py-8 sm:py-12 space-y-6">
        <nav aria-label="법적 문서 전환" className="flex items-center gap-2">
          {LEGAL_DOCUMENTS.map((tab) => {
            const active = currentPath === tab.path;
            return (
              <Link
                key={tab.path}
                to={tab.path}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-colors ${
                  active
                    ? 'bg-slate-900 text-white shadow-xs'
                    : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-100'
                }`}
              >
                {tab.label}
              </Link>
            );
          })}
        </nav>

        <article className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6 sm:p-8 space-y-8">
          <header className="border-b border-slate-100 pb-6 space-y-2">
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">{title}</h1>
            {subtitle && <p className="text-sm text-slate-500 leading-relaxed">{subtitle}</p>}
            <p className="text-xs text-slate-400">시행일: {effectiveDate}</p>
          </header>

          <div className="space-y-6 text-sm text-slate-700 leading-relaxed">{children}</div>
        </article>
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 py-5 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-400">
          <span>시행일: {effectiveDate} · AssetManager</span>
          <span>
            문의:{' '}
            <a
              href={`mailto:${LEGAL_CONTACT_EMAIL}`}
              className="text-slate-600 hover:text-slate-900 underline underline-offset-2"
            >
              {LEGAL_CONTACT_EMAIL}
            </a>
          </span>
        </div>
      </footer>
    </div>
  );
}
