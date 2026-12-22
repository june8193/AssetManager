import React from 'react';
import { RefreshCw } from 'lucide-react';
import { usePwaUpdate } from '../contexts/PwaUpdateContext';

const BANNER_VARIANTS = {
  normal: {
    iconContainerClass: 'bg-[#E8F3FF] text-[#3182F6]',
    title: '새 버전이 준비되었습니다',
    description: '업데이트를 적용하면 최신 화면으로 새로고침됩니다.',
    applyingDescription: '최신 버전을 적용하고 있습니다...',
    dismissLabel: '나중에',
    applyLabel: '업데이트',
    applyOptions: { manual: true },
  },
  blocked: {
    iconContainerClass: 'bg-[#FFF8E6] text-[#D97706]',
    title: '업데이트 적용이 지연되었습니다',
    description: '자동 새로고침이 보류되었습니다. 캐시를 정리하고 다시 불러와 주세요.',
    applyingDescription: '캐시를 정리하고 최신 버전을 불러오고 있습니다...',
    dismissLabel: '닫기',
    applyLabel: '다시 시도',
    applyOptions: { manual: true, forceClearCaches: true },
  },
};

/**
 * 작업 중 보류 등으로 업데이트 대기 상태가 되었을 때 데스크톱/모바일 공통으로 표시되는 비침해 알림 배너입니다.
 * 모바일 하단 탭바(h-16)·상단 헤더·데스크톱 사이드바와 겹치지 않는 위치에 플로팅됩니다.
 */
export default function PwaUpdateBanner() {
  const {
    status,
    updateAvailable,
    dismissed,
    reloadBlocked,
    availableVersion,
    applyUpdate,
    dismissUpdate,
  } = usePwaUpdate();

  const isApplying = status === 'applying';
  const isVisible = Boolean(updateAvailable && !dismissed && (status === 'update-available' || isApplying));

  if (!isVisible) {
    return null;
  }

  const variant = reloadBlocked ? BANNER_VARIANTS.blocked : BANNER_VARIANTS.normal;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-atomic="true"
      data-testid="pwa-update-banner"
      className="fixed z-50 bottom-[calc(4.75rem+env(safe-area-inset-bottom,0px))] left-3 right-3 md:bottom-5 md:right-5 md:left-auto md:w-full md:max-w-sm bg-white/95 backdrop-blur-md border border-[#E5E8EB] shadow-lg rounded-2xl p-4 text-[#191F28]"
    >
      <div className="flex items-start gap-3">
        <div className={`w-9 h-9 rounded-xl ${variant.iconContainerClass} flex items-center justify-center shrink-0 mt-0.5`}>
          <RefreshCw className={`w-4 h-4 ${isApplying ? 'animate-spin' : ''}`} aria-hidden="true" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="text-sm font-semibold text-[#191F28]">{variant.title}</p>
            {availableVersion?.version && (
              <span className="text-[11px] font-medium px-1.5 py-0.5 rounded bg-[#F2F4F6] text-[#4E5968]">
                v{availableVersion.version}
              </span>
            )}
          </div>
          <p className="text-xs text-[#4E5968] mt-1">
            {isApplying ? variant.applyingDescription : variant.description}
          </p>
          <div className="flex items-center justify-end gap-2 mt-3">
            <button
              type="button"
              disabled={isApplying}
              onClick={() => dismissUpdate()}
              className="px-3 py-1.5 text-xs font-medium rounded-lg text-[#4E5968] hover:bg-[#F2F4F6] transition-colors disabled:opacity-50"
            >
              {variant.dismissLabel}
            </button>
            <button
              type="button"
              disabled={isApplying}
              onClick={() => {
                void applyUpdate(variant.applyOptions);
              }}
              className="px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-[#3182F6] text-white hover:bg-[#1B64DA] transition-colors disabled:opacity-60"
            >
              {isApplying ? '적용 중...' : variant.applyLabel}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
