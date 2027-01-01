import { Image as ImageIcon, Monitor, ShieldCheck, Smartphone } from 'lucide-react';

/**
 * 기능 쇼케이스 미리보기 영역입니다.
 * screenshots 배열이 비어 있는 동안 임시 목업을 렌더링하며,
 * Ticket 03에서 WebP 스크린샷 데이터를 채우면 자동으로 실제 이미지를 표시합니다.
 */
export default function FeaturePreview({ feature }) {
  if (feature.screenshots && feature.screenshots.length > 0) {
    return (
      <div
        className={`grid gap-3 ${
          feature.screenshots.length > 1 ? 'sm:grid-cols-2' : 'grid-cols-1'
        }`}
      >
        {feature.screenshots.map((shot) => (
          <figure
            key={shot.src}
            className="overflow-hidden rounded-2xl border border-[#e5e8eb] bg-[#f2f4f6]"
          >
            <img
              src={shot.src}
              alt={shot.alt}
              width={shot.width}
              height={shot.height}
              loading="lazy"
              decoding="async"
              className="h-auto w-full object-cover"
            />
          </figure>
        ))}
      </div>
    );
  }

  const { previewMeta } = feature;
  const FrameIcon =
    previewMeta.frame === 'mobile'
      ? Smartphone
      : previewMeta.frame === 'mcp'
        ? ShieldCheck
        : Monitor;

  return (
    <div className="rounded-2xl border border-[#e5e8eb] bg-[#f2f4f6] p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2 text-xs font-semibold text-[#4e5968]">
        <span className="inline-flex items-center gap-1.5">
          <FrameIcon className="h-4 w-4 text-[#3182f6]" aria-hidden="true" />
          {previewMeta.label}
        </span>
        <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] text-[#6b7684]">
          <ImageIcon className="h-3 w-3" aria-hidden="true" />
          가상 미리보기
        </span>
      </div>

      <div className="mt-3 rounded-xl border border-[#e5e8eb] bg-white p-4">
        <div className="grid grid-cols-2 gap-3">
          {previewMeta.metrics.map((metric) => (
            <div key={metric.k} className="rounded-xl bg-[#f9fafb] p-3">
              <p className="text-[11px] font-medium text-[#6b7684]">{metric.k}</p>
              <p className="mt-1 text-base font-extrabold text-[#191f28] sm:text-lg">
                {metric.v}
              </p>
            </div>
          ))}
        </div>

        {previewMeta.bars.length > 0 ? (
          <div
            className="mt-4 flex h-24 items-end gap-2 rounded-xl bg-[#f2f4f6] p-3"
            aria-hidden="true"
          >
            {previewMeta.bars.map((heightPct, idx) => (
              <div
                key={`${feature.id}-bar-${idx}`}
                style={{ height: `${heightPct}%` }}
                className={`flex-1 rounded-t-md ${
                  idx === previewMeta.bars.length - 1 ? 'bg-[#3182f6]' : 'bg-[#b3c5ff]'
                }`}
              />
            ))}
          </div>
        ) : (
          <ol className="mt-4 space-y-2 text-xs text-[#4e5968]">
            <li className="rounded-lg bg-[#f9fafb] px-3 py-2 font-medium">
              1. AI 앱 설정에서 AssetManager MCP 주소 등록
            </li>
            <li className="rounded-lg bg-[#f9fafb] px-3 py-2 font-medium">
              2. Google 계정 로그인 및 읽기 권한 동의
            </li>
            <li className="rounded-lg bg-[#e8f3ff] px-3 py-2 font-semibold text-[#1b64da]">
              3. 연결 완료 — 아래 예시 질문으로 바로 시작
            </li>
          </ol>
        )}
      </div>
    </div>
  );
}
