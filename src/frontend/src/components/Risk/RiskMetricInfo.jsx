import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Info, Copy, Check, X } from 'lucide-react';
import {
  RISK_METRIC_DESCRIPTIONS,
  formatRiskDescriptionForCopy,
} from '../../utils/riskDomain';
import { copyTextToClipboard } from '../../utils/clipboard';

const COPY_FEEDBACK_MS = 1800;

function getMetricMeta(metricKey) {
  if (!metricKey || typeof metricKey !== 'string') return null;
  return Object.prototype.hasOwnProperty.call(RISK_METRIC_DESCRIPTIONS, metricKey)
    ? RISK_METRIC_DESCRIPTIONS[metricKey]
    : null;
}

/**
 * 리스크 지표 설명 복사 상태와 타이머를 관리하는 커스텀 훅입니다.
 *
 * @param {string} metricKey - RISK_METRIC_DESCRIPTIONS 키
 * @returns {{ copied: boolean, handleCopy: () => Promise<void> }}
 */
function useCopyRiskMetric(metricKey) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef(null);

  useEffect(() => {
    setCopied(false);
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, [metricKey]);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleCopy = useCallback(async () => {
    const text = formatRiskDescriptionForCopy(metricKey);
    if (!text) return;
    const ok = await copyTextToClipboard(text);
    if (!ok) return;
    setCopied(true);
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }
    timerRef.current = setTimeout(() => {
      setCopied(false);
      timerRef.current = null;
    }, COPY_FEEDBACK_MS);
  }, [metricKey]);

  return { copied, handleCopy };
}

/**
 * 지표 설명의 개념·계산 방법 본문을 공통 렌더링합니다.
 */
function MetricDescriptionBody({ meta, compact = false }) {
  return (
    <div className={compact ? 'space-y-2' : 'space-y-3'}>
      <div>
        <div className="text-[11px] font-semibold text-slate-500 mb-0.5">개념</div>
        <p className={`${compact ? 'text-xs' : 'text-[13px]'} text-slate-700 leading-relaxed`}>
          {meta.concept}
        </p>
      </div>
      <div className="rounded-xl bg-slate-50 border border-slate-200/70 p-2.5">
        <div className="text-[11px] font-semibold text-slate-500 mb-0.5">계산 방법</div>
        <p className={`${compact ? 'text-[11px]' : 'text-xs'} text-slate-600 leading-relaxed font-mono break-words`}>
          {meta.formula}
        </p>
      </div>
    </div>
  );
}

/**
 * 복사 버튼의 공통 UI를 렌더링합니다.
 */
function CopyDescriptionButton({ copied, onClick, fullWidth = false }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
        fullWidth ? 'w-full py-2.5 text-[13px]' : ''
      } ${
        copied
          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
          : 'bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100'
      }`}
    >
      {copied ? (
        <>
          <Check className="w-3.5 h-3.5 shrink-0" />
          <span>복사됨 ✓</span>
        </>
      ) : (
        <>
          <Copy className="w-3.5 h-3.5 shrink-0" />
          <span>설명 복사</span>
        </>
      )}
    </button>
  );
}

/**
 * PC용 지표 설명 `ⓘ` 호버/클릭 팝오버 트리거 컴포넌트입니다.
 *
 * @param {object} props
 * @param {string} props.metricKey - RISK_METRIC_DESCRIPTIONS 키
 * @param {'left'|'right'} [props.align='left'] - 팝오버 수평 정렬 기준
 * @param {string} [props.className=''] - 추가 래퍼 클래스
 */
export function RiskMetricPopoverTrigger({ metricKey, align = 'left', className = '' }) {
  const meta = getMetricMeta(metricKey);
  const [isOpen, setIsOpen] = useState(false);
  const [isPinned, setIsPinned] = useState(false);
  const wrapperRef = useRef(null);
  const { copied, handleCopy } = useCopyRiskMetric(metricKey);

  useEffect(() => {
    if (!isOpen) return undefined;

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
        setIsPinned(false);
      }
    };

    const handlePointerOutside = (event) => {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target)) {
        setIsOpen(false);
        setIsPinned(false);
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    document.addEventListener('mousedown', handlePointerOutside);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.removeEventListener('mousedown', handlePointerOutside);
    };
  }, [isOpen]);

  if (!meta) return null;

  const handleToggleClick = (event) => {
    event.stopPropagation();
    if (!isOpen) {
      setIsOpen(true);
      setIsPinned(true);
    } else if (!isPinned) {
      setIsPinned(true);
    } else {
      setIsOpen(false);
      setIsPinned(false);
    }
  };

  return (
    <span
      ref={wrapperRef}
      className={`relative inline-flex items-center ${className}`}
      onMouseEnter={() => setIsOpen(true)}
      onMouseLeave={() => {
        if (!isPinned) setIsOpen(false);
      }}
      onBlur={(event) => {
        if (
          isOpen &&
          event.relatedTarget &&
          wrapperRef.current &&
          !wrapperRef.current.contains(event.relatedTarget)
        ) {
          setIsOpen(false);
          setIsPinned(false);
        }
      }}
    >
      <button
        type="button"
        data-metric-key={metricKey}
        aria-label={`${meta.title} 설명 보기`}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        onClick={handleToggleClick}
        className="inline-flex items-center justify-center w-4 h-4 rounded-full text-slate-400 hover:text-blue-600 hover:bg-blue-50 focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-colors"
      >
        <Info className="w-3.5 h-3.5" aria-hidden="true" />
      </button>

      {isOpen && (
        <div
          role="dialog"
          aria-label={meta.title}
          onClick={(e) => e.stopPropagation()}
          className={`absolute top-full mt-2 z-40 w-72 sm:w-80 rounded-2xl bg-white border border-slate-200 shadow-xl p-4 text-left normal-case tracking-normal font-normal ${
            align === 'right' ? 'right-0' : 'left-0'
          }`}
        >
          <div className="flex items-start justify-between gap-2 mb-2.5">
            <h4 className="text-xs font-bold text-slate-900 leading-snug">{meta.title}</h4>
            <button
              type="button"
              aria-label="닫기"
              onClick={() => {
                setIsOpen(false);
                setIsPinned(false);
              }}
              className="text-slate-400 hover:text-slate-600 p-0.5 rounded-lg"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          <MetricDescriptionBody meta={meta} compact />

          <div className="mt-3 pt-2.5 border-t border-slate-100 flex justify-end">
            <CopyDescriptionButton copied={copied} onClick={handleCopy} />
          </div>
        </div>
      )}
    </span>
  );
}

/**
 * 모바일용 지표 설명 `ⓘ` 트리거 버튼 컴포넌트입니다.
 *
 * @param {object} props
 * @param {string} props.metricKey - RISK_METRIC_DESCRIPTIONS 키
 * @param {(metricKey: string) => void} props.onOpen - 바텀시트 열기 콜백
 * @param {string} [props.className=''] - 추가 클래스
 */
export function RiskMetricSheetTrigger({ metricKey, onOpen, className = '' }) {
  const meta = getMetricMeta(metricKey);
  if (!meta) return null;

  return (
    <button
      type="button"
      data-metric-key={metricKey}
      aria-label={`${meta.title} 설명 보기`}
      onClick={(event) => {
        event.stopPropagation();
        onOpen?.(metricKey);
      }}
      className={`inline-flex items-center justify-center w-5 h-5 rounded-full text-[#8B95A1] hover:text-[#3182F6] hover:bg-[#E8F3FF] active:bg-[#E8F3FF] focus:outline-none focus:ring-2 focus:ring-[#3182F6]/30 transition-colors ${className}`}
    >
      <Info className="w-3.5 h-3.5" aria-hidden="true" />
    </button>
  );
}

/**
 * 모바일용 하단 바텀시트 지표 설명 패널 컴포넌트입니다.
 *
 * @param {object} props
 * @param {string|null} props.metricKey - 현재 표시할 지표 키 (null이면 닫힘)
 * @param {() => void} props.onClose - 닫기 콜백
 */
export function RiskMetricBottomSheet({ metricKey, onClose }) {
  const meta = getMetricMeta(metricKey);
  const { copied, handleCopy } = useCopyRiskMetric(metricKey);

  useEffect(() => {
    if (!meta) return undefined;

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose?.();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [meta, onClose]);

  if (!meta) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center">
      <div
        data-testid="risk-bottom-sheet-backdrop"
        onClick={() => onClose?.()}
        className="fixed inset-0 bg-black/40 backdrop-blur-[1px]"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={meta.title}
        onClick={(e) => e.stopPropagation()}
        className="relative z-10 w-full max-w-lg bg-white rounded-t-3xl px-5 pt-3 pb-6 shadow-2xl border-t border-[#E5E8EB]"
      >
        <div className="w-10 h-1 rounded-full bg-[#D1D6DB] mx-auto mb-3" />

        <div className="flex items-start justify-between gap-3 mb-3.5">
          <h3 className="text-[15px] font-bold text-[#191F28] leading-snug">{meta.title}</h3>
          <button
            type="button"
            aria-label="닫기"
            onClick={() => onClose?.()}
            className="p-1.5 -mr-1 rounded-full text-[#8B95A1] hover:bg-[#F2F4F6] hover:text-[#191F28]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <MetricDescriptionBody meta={meta} />

        <div className="mt-5">
          <CopyDescriptionButton copied={copied} onClick={handleCopy} fullWidth />
        </div>
      </div>
    </div>
  );
}
