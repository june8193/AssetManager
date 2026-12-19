import React from 'react';
import { RefreshCw } from 'lucide-react';
import { usePwaUpdate } from '../contexts/PwaUpdateContext';

/**
 * 작업 중 보류 등으로 업데이트 대기 상태가 되었을 때 데스크톱/모바일 공통으로 표시되는 비침해 알림 배너입니다.
 * 모바일 하단 탭바(h-16)·상단 헤더·데스크톱 사이드바와 겹치지 않는 위치에 플로팅됩니다.
 */
export default function PwaUpdateBanner() {
  const { status, updateAvailable, dismissed, availableVersion, applyUpdate, dismissUpdate } =
    usePwaUpdate();

  const isApplying = status === 'applying';
  const isVisible = Boolean(updateAvailable && !dismissed && (status === 'update-available' || isApplying));

  if (!isVisible) {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      aria-atomic="true"
      data-testid="pwa-update-banner"
      className="fixed z-50 bottom-[calc(4.75rem+env(safe-area-inset-bottom,0px))] left-3 right-3 md:bottom-5 md:right-5 md:left-auto md:w-full md:max-w-sm bg-white/95 backdrop-blur-md border border-[#E5E8EB] shadow-lg rounded-2xl p-4 text-[#191F28]"
    >
      <div className="flex items-start gap-3">
        <div className="w-9 h-9 rounded-xl bg-[#E8F3FF] text-[#3182F6] flex items-center justify-center shrink-0 mt-0.5">
          <RefreshCw className={`w-4 h-4 ${isApplying ? 'animate-spin' : ''}`} aria-hidden="true" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="text-sm font-semibold text-[#191F28]">새 버전이 준비되었습니다</p>
            {availableVersion?.version && (
              <span className="text-[11px] font-medium px-1.5 py-0.5 rounded bg-[#F2F4F6] text-[#4E5968]">
                v{availableVersion.version}
              </span>
            )}
          </div>
          <p className="text-xs text-[#4E5968] mt-1">
            {isApplying
              ? '최신 버전을 적용하고 있습니다...'
              : '업데이트를 적용하면 최신 화면으로 새로고침됩니다.'}
          </p>
          <div className="flex items-center justify-end gap-2 mt-3">
            <button
              type="button"
              disabled={isApplying}
              onClick={() => dismissUpdate()}
              className="px-3 py-1.5 text-xs font-medium rounded-lg text-[#4E5968] hover:bg-[#F2F4F6] transition-colors disabled:opacity-50"
            >
              나중에
            </button>
            <button
              type="button"
              disabled={isApplying}
              onClick={() => {
                void applyUpdate({ manual: true });
              }}
              className="px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-[#3182F6] text-white hover:bg-[#1B64DA] transition-colors disabled:opacity-60"
            >
              {isApplying ? '적용 중...' : '업데이트'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
