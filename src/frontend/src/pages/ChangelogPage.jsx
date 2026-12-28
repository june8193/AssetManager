import React from 'react';
import ChangelogList from '../components/ChangelogList';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';
import { useChangelog } from '../hooks/useChangelog';

/**
 * PC 데스크톱 업데이트 내역(Changelog) 페이지 컴포넌트입니다.
 */
const ChangelogPage = () => {
  const { currentVersion, releases, loading, error, retry } = useChangelog();

  return (
    <PageShell>
      <PageHeader
        title="업데이트 내역"
        description="AssetManager 버전별 주요 기능 추가 및 개선·수정 이력을 확인할 수 있습니다."
        actions={
          currentVersion && (
            <span className="rounded-full border border-slate-200/80 bg-slate-100 px-3 py-1 font-mono text-xs font-semibold tabular-nums text-slate-700">
              현재 버전 v{currentVersion}
            </span>
          )
        }
      />

      <ChangelogList
        releases={releases}
        loading={loading}
        error={error}
        onRetry={retry}
      />
    </PageShell>
  );
};

export default ChangelogPage;
