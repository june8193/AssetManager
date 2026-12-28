import React, { useState } from 'react';
import { RefreshCw, CheckCircle2, XCircle, AlertCircle, Server, Database } from 'lucide-react';
import { apiClient } from '../services/apiClient';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';

/**
 * 증권사 API 연결 상태 점검 페이지 컴포넌트입니다.
 * 등록된 계좌들의 인증 토큰 발급 및 API 연결 가능 여부를 클린 라이트 카드로 표시합니다.
 */
const ConnectionPage = () => {
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const runTest = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.get('/api/connection/test');
      setResults(data?.data);
    } catch (err) {
      if (err?.status) {
        setError(err.detail || 'API 연결 테스트 중 알 수 없는 오류가 발생했습니다.');
      } else {
        setError('백엔드 서버에 연결할 수 없습니다. 서버가 실행 중인지 확인해 주세요. (기본 포트: 8000)');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="API 연결"
        description="등록된 증권사 계정의 인증 토큰 발급과 서버 연결 상태를 실시간으로 점검합니다."
        actions={
          <button
            type="button"
            onClick={runTest}
            disabled={loading}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold shadow-xs transition-colors ${
              loading
                ? 'cursor-not-allowed bg-slate-100 text-slate-400 border border-slate-200'
                : 'bg-blue-600 text-white hover:bg-blue-700'
            }`}
          >
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            {loading ? '테스트 진행 중...' : '전체 연결 테스트 시작'}
          </button>
        }
      />

      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-700"
        >
          <AlertCircle className="mt-0.5 shrink-0" size={18} />
          <div>
            <p className="font-semibold">오류가 발생했습니다</p>
            <p className="mt-0.5 text-rose-600">{error}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {results ? (
          results.map((res, idx) => (
            <div
              key={`${res.broker}-${res.account}-${idx}`}
              className="flex flex-col justify-between rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm"
            >
              <div>
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <div
                      className={`shrink-0 rounded-lg border p-2.5 ${
                        res.api_success
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-600'
                          : 'border-rose-200 bg-rose-50 text-rose-600'
                      }`}
                    >
                      <Server size={18} />
                    </div>
                    <div className="min-w-0">
                      <h2 className="truncate text-base font-bold text-slate-900">{res.broker}</h2>
                      <p className="truncate text-sm text-slate-500">{res.account}</p>
                    </div>
                  </div>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold ${
                      res.api_success
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        : 'border-rose-200 bg-rose-50 text-rose-700'
                    }`}
                  >
                    {res.api_success ? (
                      <>
                        <CheckCircle2 size={14} />
                        연결 정상
                      </>
                    ) : (
                      <>
                        <XCircle size={14} />
                        연결 실패
                      </>
                    )}
                  </span>
                </div>

                <dl className="mb-4 divide-y divide-slate-100 text-sm">
                  <div className="flex items-center justify-between py-2.5">
                    <dt className="text-slate-500">인증 토큰 발급</dt>
                    <dd
                      className={`font-semibold ${
                        res.token_success ? 'text-emerald-600' : 'text-rose-600'
                      }`}
                    >
                      {res.token_success ? '성공' : '실패'}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between py-2.5">
                    <dt className="text-slate-500">연결 계좌 번호</dt>
                    <dd className="font-mono font-semibold tabular-nums text-slate-800">
                      {res.acct_no || '미조회'}
                    </dd>
                  </div>
                </dl>
              </div>

              <div
                className={`rounded-lg border px-3.5 py-2.5 text-sm font-medium ${
                  res.api_success
                    ? 'border-emerald-100 bg-emerald-50/70 text-emerald-700'
                    : 'border-rose-100 bg-rose-50/70 text-rose-700'
                }`}
              >
                {res.message}
              </div>
            </div>
          ))
        ) : (
          !loading && (
            <div className="col-span-full flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-white px-6 py-16 text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
                <Database size={24} />
              </div>
              <p className="text-sm font-semibold text-slate-700">
                연결 상태 점검 결과가 없습니다
              </p>
              <p className="mt-1 text-xs text-slate-500">
                상단의 &apos;전체 연결 테스트 시작&apos; 버튼을 클릭해 증권사 API 연결을 점검하세요.
              </p>
            </div>
          )
        )}
      </div>
    </PageShell>
  );
};

export default ConnectionPage;
