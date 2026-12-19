import React, { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import { changelogService, getApiErrorMessage } from '../services';
import ChangelogList from '../components/ChangelogList';

/**
 * PC 데스크톱 업데이트 내역(Changelog) 페이지 컴포넌트입니다.
 */
const ChangelogPage = () => {
  const [currentVersion, setCurrentVersion] = useState('');
  const [releases, setReleases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;

    changelogService
      .getChangelog()
      .then((data) => {
        if (cancelled) return;
        setCurrentVersion(data?.current_version || '');
        setReleases(Array.isArray(data?.releases) ? data.releases : []);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(getApiErrorMessage(err, '업데이트 내역을 불러오지 못했습니다.'));
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [reloadToken]);

  const handleRetry = () => {
    setLoading(true);
    setError(null);
    setReloadToken((prev) => prev + 1);
  };

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="mb-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2.5">
            <History className="text-blue-600" size={26} />
            업데이트 내역
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            AssetManager 버전별 주요 기능 추가 및 개선·수정 이력을 확인할 수 있습니다.
          </p>
        </div>
        {currentVersion && (
          <span className="self-start sm:self-auto px-3 py-1 rounded-full bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700 font-mono">
            현재 버전 v{currentVersion}
          </span>
        )}
      </div>

      <ChangelogList
        releases={releases}
        loading={loading}
        error={error}
        onRetry={handleRetry}
      />
    </div>
  );
};

export default ChangelogPage;
