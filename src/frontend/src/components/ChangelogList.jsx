import React, { useState } from 'react';
import { AlertCircle, RefreshCw, History, ChevronDown, ChevronUp } from 'lucide-react';

/**
 * 섹션 유형별 컬러 배지 스타일 매핑
 */
const SECTION_BADGE_STYLES = {
  Added: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Changed: 'bg-blue-50 text-blue-700 border-blue-200',
  Fixed: 'bg-rose-50 text-rose-700 border-rose-200',
  Improved: 'bg-violet-50 text-violet-700 border-violet-200',
  Removed: 'bg-slate-100 text-slate-700 border-slate-300',
};

const DEFAULT_SECTION_BADGE_STYLE = 'bg-slate-100 text-slate-600 border-slate-200';

/**
 * 마크다운 인라인 서식(**굵게**, `코드`)을 dangerouslySetInnerHTML 없이 React 노드로 안전하게 변환합니다.
 *
 * @param {string} text - 원본 텍스트
 * @returns {Array<React.ReactNode>}
 */
function renderInlineFormatting(text) {
  if (!text) return null;

  const tokens = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((token, idx) => {
    if (token.startsWith('**') && token.endsWith('**') && token.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {token.slice(2, -2)}
        </strong>
      );
    }
    if (token.startsWith('`') && token.endsWith('`') && token.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-800 font-mono text-[12px]"
        >
          {token.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{token}</React.Fragment>;
  });
}

/**
 * PC·모바일 공용 업데이트 내역(Changelog) 버전 카드 리스트 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {Array} [props.releases=[]] - 버전별 릴리즈 목록
 * @param {boolean} [props.loading=false] - 로딩 상태 여부
 * @param {string|null} [props.error=null] - 오류 메시지
 * @param {Function} [props.onRetry] - 오류 시 재시도 핸들러
 */
const ChangelogList = ({ releases = [], loading = false, error = null, onRetry }) => {
  const [toggledVersions, setToggledVersions] = useState({});

  const toggleRelease = (version, currentlyExpanded) => {
    setToggledVersions((prev) => ({
      ...prev,
      [version]: !currentlyExpanded,
    }));
  };

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        업데이트 내역을 불러오는 중입니다...
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-rose-50 border border-rose-200 rounded-xl p-6 flex flex-col items-center gap-3 text-center">
        <AlertCircle className="text-rose-500" size={24} />
        <p className="text-sm font-medium text-rose-700">{error}</p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-rose-200 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition-colors"
          >
            <RefreshCw size={14} />
            다시 시도
          </button>
        )}
      </div>
    );
  }

  if (!releases || releases.length === 0) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 flex flex-col items-center gap-2 text-center text-slate-500">
        <History className="text-slate-300" size={28} />
        <p className="text-sm">표시할 업데이트 내역이 없습니다.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {releases.map((release, index) => {
        const isExpanded =
          release.version in toggledVersions
            ? toggledVersions[release.version]
            : index < 3;

        return (
          <section
            key={release.version}
            className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
          >
            <button
              type="button"
              aria-expanded={isExpanded}
              onClick={() => toggleRelease(release.version, isExpanded)}
              className="w-full px-5 py-4 flex items-center justify-between gap-3 text-left hover:bg-slate-50/70 transition-colors"
            >
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="text-base font-bold text-slate-900 font-mono tabular-nums">
                  v{release.version}
                </span>
                {release.is_latest && (
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-blue-100 text-blue-700">
                    최신
                  </span>
                )}
                <span className="text-xs text-slate-400 font-mono tabular-nums">{release.date}</span>
              </div>
              <span className="text-slate-400 flex-shrink-0">
                {isExpanded ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
              </span>
            </button>

            {isExpanded && (
              <div className="px-5 pb-5 pt-2 border-t border-slate-100 flex flex-col gap-4">
                {(release.sections || []).map((section) => {
                  const badgeStyle =
                    SECTION_BADGE_STYLES[section.type] || DEFAULT_SECTION_BADGE_STYLE;

                  return (
                    <div key={section.type} className="flex flex-col gap-2">
                      <div>
                        <span
                          className={`inline-block px-2 py-0.5 rounded-md border text-xs font-semibold ${badgeStyle}`}
                        >
                          {section.type}
                        </span>
                      </div>
                      <ul className="flex flex-col gap-2 pl-1">
                        {(section.items || []).map((item, itemIdx) => (
                          <li key={itemIdx} className="text-sm text-slate-700 leading-relaxed">
                            <div>{renderInlineFormatting(item.title)}</div>
                            {item.details && item.details.length > 0 && (
                              <ul className="mt-1 pl-4 flex flex-col gap-1 list-disc text-xs text-slate-500">
                                {item.details.map((detail, detailIdx) => (
                                  <li key={detailIdx}>{renderInlineFormatting(detail)}</li>
                                ))}
                              </ul>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
};

export default ChangelogList;
