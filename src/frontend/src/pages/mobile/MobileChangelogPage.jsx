import React from 'react';
import { History } from 'lucide-react';
import ChangelogList from '../../components/ChangelogList';
import { useChangelog } from '../../hooks/useChangelog';

/**
 * 모바일 전용 업데이트 내역(Changelog) 페이지 컴포넌트입니다. (`/m/changelog`)
 * 공통 버전 카드 리스트(`ChangelogList`)를 재사용하여 모바일 뷰포트에 맞게 표시합니다.
 */
export default function MobileChangelogPage() {
  const { currentVersion, releases, loading, error, retry } = useChangelog();

  return (
    <div className="space-y-3 max-w-md mx-auto pb-6">
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-full bg-[#E8F3FF] text-[#3182F6] flex items-center justify-center flex-shrink-0">
            <History className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <p className="text-[13px] font-bold text-[#191F28] truncate">릴리즈 노트</p>
            <p className="text-[11px] text-[#8B95A1] truncate">버전별 주요 변경 이력</p>
          </div>
        </div>
        {currentVersion && (
          <span className="flex-shrink-0 px-2.5 py-1 rounded-full bg-[#F2F4F6] text-[11px] font-semibold text-[#4E5968] font-mono tabular-nums">
            현재 버전 v{currentVersion}
          </span>
        )}
      </section>

      <ChangelogList
        releases={releases}
        loading={loading}
        error={error}
        onRetry={retry}
      />
    </div>
  );
}
