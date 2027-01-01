import { Monitor, ShieldCheck, Smartphone } from 'lucide-react';

const FRAME_ICONS = {
  mobile: Smartphone,
  desktop: Monitor,
  mcp: ShieldCheck,
};

function ScreenshotFrame({ shot, isInitialTab }) {
  const isMobile = shot.frame === 'mobile';
  // 첫 활성 탭은 즉시 로딩하고, 숨겨진 비활성 탭은 지연 로딩·낮은 우선순위로 초기 대역폭 경합을 줄입니다.
  const imgPriorityProps = isInitialTab
    ? { loading: 'eager' }
    : { loading: 'lazy', fetchPriority: 'low' };

  if (isMobile) {
    return (
      <figure className="flex flex-col items-center rounded-2xl border border-[#e5e8eb] bg-[#f2f4f6] px-4 py-5">
        <div className="w-full max-w-[260px] rounded-[2rem] border-[6px] border-[#191f28] bg-[#191f28] shadow-md">
          <div className="mx-auto my-1.5 h-1.5 w-14 rounded-full bg-[#333d4b]" aria-hidden="true" />
          <div className="overflow-hidden rounded-[1.5rem] bg-white">
            <img
              src={shot.src}
              alt={shot.alt}
              width={shot.width}
              height={shot.height}
              decoding="async"
              {...imgPriorityProps}
              className="block h-auto w-full"
            />
          </div>
        </div>
        {shot.caption && (
          <figcaption className="mt-3 text-center text-xs font-medium text-[#6b7684]">
            {shot.caption}
          </figcaption>
        )}
      </figure>
    );
  }

  return (
    <figure className="rounded-2xl border border-[#e5e8eb] bg-[#f2f4f6] p-2.5 sm:p-3">
      <div className="overflow-hidden rounded-xl border border-[#e5e8eb] bg-white shadow-xs">
        <div
          className="flex items-center gap-1.5 border-b border-[#e5e8eb] bg-[#f9fafb] px-3 py-2"
          aria-hidden="true"
        >
          <span className="h-2.5 w-2.5 rounded-full bg-[#e5e8eb]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e5e8eb]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e5e8eb]" />
          <span className="ml-2 truncate rounded-md bg-white px-2.5 py-0.5 text-[10px] font-medium text-[#8b95a1] ring-1 ring-[#e5e8eb]">
            AssetManager · 가상 샘플 화면
          </span>
        </div>
        <img
          src={shot.src}
          alt={shot.alt}
          width={shot.width}
          height={shot.height}
          decoding="async"
          {...imgPriorityProps}
          className="block h-auto w-full"
        />
      </div>
      {shot.caption && (
        <figcaption className="mt-2.5 text-center text-xs font-medium text-[#6b7684]">
          {shot.caption}
        </figcaption>
      )}
    </figure>
  );
}

/**
 * 기능 쇼케이스 미리보기 영역입니다.
 * 실제 앱 WebP 스크린샷이 지정된 탭은 디바이스/브라우저 프레임으로 렌더링하며,
 * AI 비서 연동(MCP) 탭처럼 스크린샷이 없는 경우 요약 흐름 카드를 표시합니다.
 */
export default function FeaturePreview({ feature, isInitialTab = false }) {
  if (feature.screenshots && feature.screenshots.length > 0) {
    return (
      <div
        className={`grid gap-3 ${
          feature.screenshots.length > 1 ? 'sm:grid-cols-2' : 'grid-cols-1'
        }`}
      >
        {feature.screenshots.map((shot) => (
          <ScreenshotFrame key={shot.src} shot={shot} isInitialTab={isInitialTab} />
        ))}
      </div>
    );
  }

  const { previewMeta } = feature;
  const FrameIcon = FRAME_ICONS[previewMeta.frame] || Monitor;

  return (
    <div className="rounded-2xl border border-[#e5e8eb] bg-[#f2f4f6] p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2 text-xs font-semibold text-[#4e5968]">
        <span className="inline-flex items-center gap-1.5">
          <FrameIcon className="h-4 w-4 text-[#3182f6]" aria-hidden="true" />
          {previewMeta.label}
        </span>
      </div>

      <div className="mt-3 rounded-xl border border-[#e5e8eb] bg-white p-4">
        <div className="grid grid-cols-2 gap-3">
          {previewMeta.metrics.map((metric) => (
            <div key={metric.label} className="rounded-xl bg-[#f9fafb] p-3">
              <p className="text-[11px] font-medium text-[#6b7684]">{metric.label}</p>
              <p className="mt-1 text-base font-extrabold text-[#191f28] sm:text-lg">
                {metric.value}
              </p>
            </div>
          ))}
        </div>

        {previewMeta.steps && (
          <ol className="mt-4 space-y-2 text-xs text-[#4e5968]">
            {previewMeta.steps.map((stepText, idx) => {
              const isLast = idx === previewMeta.steps.length - 1;
              return (
                <li
                  key={stepText}
                  className={`rounded-lg px-3 py-2 ${
                    isLast
                      ? 'bg-[#e8f3ff] font-semibold text-[#1b64da]'
                      : 'bg-[#f9fafb] font-medium'
                  }`}
                >
                  {stepText}
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </div>
  );
}
