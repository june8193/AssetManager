import React from 'react';
import { ListChecks, Plus, Trash2, ArrowRight } from 'lucide-react';
import { formatWithCommas, formatKoreanAmount } from '../../../utils/formatters';
import {
  BROKERAGE_TX_TYPE_OPTIONS,
  getAccountDisplayName,
} from '../../../utils/snapshotCalculator';
import {
  getAllowedAssetsForType,
  getAssetCurrency,
  isCashAsset,
  isSameId,
} from '../../../utils/ledgerTransactionEngine';

const sanitizeNumericInput = (raw) => raw.replace(/[^0-9.]/g, '');

const getCurrencySymbol = (currency) => (currency === 'USD' ? '$' : '₩');

const formatAssetOptionLabel = (asset) => `${asset.name} (${asset.ticker})`;

/**
 * 원화(KRW) 총액 하단에 억/만 단위 한글 금액 보조 텍스트를 렌더링합니다.
 */
const KoreanAmountHint = ({ amount, currency }) => {
  const text = formatKoreanAmount(amount, { currency });
  if (!text) return null;
  return (
    <p className="mt-0.5 text-[10px] font-sans font-normal text-slate-500 text-right truncate">
      {text}
    </p>
  );
};

/**
 * 증권계좌 4단계 전용 전 거래 유형 인라인 입력 테이블 컴포넌트 (프로토타입 확정 안 A)
 * 열 순서: 날짜 | 유형 | 종목/대상 | 수량·단가 / 금액 | 메모 | 동작
 */
export const BrokerageTransactionTable = ({
  accId,
  accounts = [],
  assets = [],
  incomingTransfers = [],
  existingTxs = [],
  newTransactions = [],
  loadingExistingTxs = false,
  inputDate = '',
  onAddTx,
  onRemoveTx,
  onUpdateTx,
}) => {
  const eligibleTargetAccounts = accounts.filter(
    (a) => a.is_active && String(a.id) !== String(accId)
  );
  const cashAssets = assets.filter(isCashAsset);

  const resolveAsset = (assetId) =>
    assetId !== undefined && assetId !== null && assetId !== ''
      ? assets.find((a) => isSameId(a.id, assetId)) || null
      : null;

  return (
    <div className="space-y-4" data-testid={`transaction-table-${accId}`}>
      <div className="flex items-center justify-between">
        <h4 className="font-bold text-slate-800 flex items-center gap-2">
          <ListChecks size={18} className="text-slate-500" /> 기간 내 거래 내역 (기존: {existingTxs.length}건 / 신규: {newTransactions.length}건
          {incomingTransfers.length > 0 ? ` / 이체 입금: ${incomingTransfers.length}건` : ''})
        </h4>
        <button
          type="button"
          onClick={() => onAddTx?.(accId)}
          className="text-xs bg-blue-50 hover:bg-blue-100 text-blue-600 px-3 py-1.5 rounded-lg font-bold transition-colors flex items-center gap-1 border border-blue-100"
        >
          <Plus size={14} /> 신규 거래 추가
        </button>
      </div>

      <div className="border border-slate-200 rounded-xl overflow-hidden bg-white shadow-sm overflow-x-auto">
        <table className="w-full min-w-[920px] text-left text-xs border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200 text-slate-500 sticky top-0">
            <tr>
              <th className="px-3 py-3 font-semibold w-[13%]">날짜</th>
              <th className="px-3 py-3 font-semibold w-[12%]">유형</th>
              <th className="px-3 py-3 font-semibold w-[22%]">종목/대상</th>
              <th className="px-3 py-3 font-semibold w-[32%] text-right">수량·단가 / 금액</th>
              <th className="px-3 py-3 font-semibold w-[15%]">메모</th>
              <th className="px-3 py-3 font-semibold w-[6%] text-center">동작</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {/* 기존 거래 내역 (읽기 전용) */}
            {loadingExistingTxs ? (
              <tr>
                <td colSpan="6" className="text-center py-10 text-slate-400">기존 거래 내역 불러오는 중...</td>
              </tr>
            ) : existingTxs.length === 0 && newTransactions.length === 0 && incomingTransfers.length === 0 ? (
              <tr>
                <td colSpan="6" className="text-center py-10 text-slate-400">기록된 거래 내역이 없습니다. 신규 거래를 추가해 보세요.</td>
              </tr>
            ) : (
              existingTxs.map((tx) => {
                const displayAmount =
                  tx.currency === 'USD'
                    ? `$${Number(tx.total_amount || 0).toLocaleString()}`
                    : `${Number(tx.total_amount || 0).toLocaleString()}원`;
                const isStock = tx.asset_ticker && tx.asset_ticker !== 'KRW' && tx.asset_ticker !== 'USD';
                const displayValue = isStock && tx.quantity > 0
                  ? `${Number(tx.quantity || 0).toLocaleString()}주 / ${displayAmount}`
                  : displayAmount;

                return (
                  <tr key={tx.id} className="bg-slate-50/50 text-slate-500 hover:bg-slate-50">
                    <td className="px-3 py-3 font-mono whitespace-nowrap">{tx.transaction_date}</td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <span className="px-1.5 py-0.5 rounded-full font-bold text-[9px] bg-slate-200 text-slate-600">
                        {tx.type} (기존)
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      {tx.asset_name ? (
                        <div>
                          <span className="font-semibold text-slate-700">{tx.asset_name}</span>
                          <span className="text-[10px] text-slate-400 font-mono ml-1">({tx.asset_ticker})</span>
                        </div>
                      ) : (
                        '-'
                      )}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-medium text-slate-700 whitespace-nowrap">
                      {displayValue}
                    </td>
                    <td className="px-3 py-3 text-slate-400 truncate max-w-[160px]" title={tx.memo}>
                      {tx.memo || '-'}
                    </td>
                    <td className="px-3 py-3 text-center text-[10px] text-slate-400 font-medium whitespace-nowrap">
                      읽기 전용
                    </td>
                  </tr>
                );
              })
            )}

            {/* 타 계좌발 연동 이체 입금 내역 (읽기 전용) */}
            {incomingTransfers.map((tx, idx) => (
              <tr key={`incoming-${idx}`} className="bg-purple-50/40 text-slate-700 hover:bg-purple-50/60 border-l-4 border-purple-400">
                <td className="px-3 py-3 font-mono whitespace-nowrap">{tx.date || tx.transaction_date || inputDate}</td>
                <td className="px-3 py-3 whitespace-nowrap">
                  <span className="px-1.5 py-0.5 rounded-full font-bold text-[9px] bg-purple-100 text-purple-700 border border-purple-200">
                    DEPOSIT (이체 연동: {tx.source_account_name})
                  </span>
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-1">
                    <span className="font-semibold text-purple-900">{tx.source_account_name}</span>
                    <span className="text-[10px] text-purple-600 bg-purple-100 px-1 py-0.5 rounded font-medium flex items-center gap-0.5">
                      <ArrowRight size={10} /> 출발
                    </span>
                  </div>
                </td>
                <td className="px-3 py-3 text-right font-mono font-semibold text-purple-900 whitespace-nowrap">
                  {formatWithCommas(tx.amount || tx.total_amount || 0)}원
                </td>
                <td className="px-3 py-3 text-purple-700 truncate max-w-[160px]" title={tx.memo}>
                  {tx.memo || '-'}
                </td>
                <td className="px-3 py-3 text-center text-[10px] text-purple-600 font-medium whitespace-nowrap">
                  읽기 전용 (이체 연동)
                </td>
              </tr>
            ))}

            {/* 신규 거래 내역 (유형별 조건부 셀 + 환전 보조 줄) */}
            {newTransactions.map((tx, idx) => {
              const isTransfer = tx.type === 'TRANSFER';
              const isExchange = tx.type === 'EXCHANGE';
              const isTrade = tx.type === 'BUY' || tx.type === 'SELL';
              const allowedAssets = getAllowedAssetsForType(tx.type, assets);
              const srcAsset = resolveAsset(tx.asset_id);
              const targetAsset = resolveAsset(tx.target_asset_id);
              const srcCurrency = srcAsset ? getAssetCurrency(srcAsset) : (tx.currency || 'KRW');
              const targetCurrency = targetAsset ? getAssetCurrency(targetAsset) : (srcCurrency === 'KRW' ? 'USD' : 'KRW');
              const srcSymbol = getCurrencySymbol(srcCurrency);
              const targetSymbol = getCurrencySymbol(targetCurrency);
              const eligibleExchangeTargets = cashAssets.filter((a) => !isSameId(a.id, tx.asset_id));

              return (
                <React.Fragment key={`new-${idx}`}>
                  <tr className="bg-blue-50/10 hover:bg-blue-50/20 align-top">
                    {/* 날짜 */}
                    <td className="px-2 py-2">
                      <input
                        type="date"
                        aria-label="거래 날짜"
                        value={tx.date || inputDate}
                        onChange={(e) => onUpdateTx?.(accId, idx, 'date', e.target.value)}
                        className="w-full px-2 py-1.5 text-xs border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white"
                      />
                    </td>

                    {/* 유형 */}
                    <td className="px-2 py-2">
                      <select
                        aria-label="거래 유형"
                        value={tx.type}
                        onChange={(e) => onUpdateTx?.(accId, idx, 'type', e.target.value)}
                        className="w-full px-2 py-1.5 text-xs border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white font-semibold text-slate-800"
                      >
                        {BROKERAGE_TX_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </td>

                    {/* 종목/대상 */}
                    <td className="px-2 py-2">
                      {isTransfer ? (
                        <select
                          aria-label="도착 계좌"
                          value={tx.target_account_id || ''}
                          onChange={(e) => {
                            const val = e.target.value ? Number(e.target.value) : null;
                            onUpdateTx?.(accId, idx, 'target_account_id', val);
                          }}
                          className={`w-full px-2 py-1.5 text-xs border rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white font-medium ${
                            !tx.target_account_id
                              ? 'border-amber-300 text-amber-700 bg-amber-50/40'
                              : 'border-slate-200 text-slate-700'
                          }`}
                        >
                          <option value="">-- 도착 계좌 선택 --</option>
                          {eligibleTargetAccounts.map((a) => (
                            <option key={a.id} value={a.id}>
                              {getAccountDisplayName(a)}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <select
                          aria-label="종목/자산"
                          value={tx.asset_id ?? ''}
                          onChange={(e) => onUpdateTx?.(accId, idx, 'asset_id', e.target.value)}
                          className={`w-full px-2 py-1.5 text-xs border rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white font-medium ${
                            !tx.asset_id
                              ? 'border-amber-300 text-amber-700 bg-amber-50/40'
                              : 'border-slate-200 text-slate-700'
                          }`}
                        >
                          <option value="">-- 종목/자산 선택 --</option>
                          {allowedAssets.map((a) => (
                            <option key={a.id} value={a.id}>
                              {formatAssetOptionLabel(a)}
                            </option>
                          ))}
                        </select>
                      )}
                    </td>

                    {/* 수량·단가 / 금액 */}
                    <td className="px-2 py-2">
                      {isTrade ? (
                        <div>
                          <div className="flex items-center gap-1 justify-end">
                            <input
                              type="text"
                              aria-label="수량"
                              placeholder="수량"
                              value={formatWithCommas(tx.quantity ?? '')}
                              onChange={(e) => onUpdateTx?.(accId, idx, 'quantity', sanitizeNumericInput(e.target.value))}
                              className="w-16 px-2 py-1.5 text-xs text-right border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 font-mono bg-white"
                            />
                            <span className="text-slate-400 font-bold">×</span>
                            <div className="relative">
                              <input
                                type="text"
                                aria-label="단가"
                                placeholder="단가"
                                value={formatWithCommas(tx.price ?? '')}
                                onChange={(e) => onUpdateTx?.(accId, idx, 'price', sanitizeNumericInput(e.target.value))}
                                className="w-24 pl-2 pr-5 py-1.5 text-xs text-right border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 font-mono bg-white"
                              />
                              <span className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[10px] text-slate-400 font-bold">
                                {srcSymbol}
                              </span>
                            </div>
                            <span className="text-slate-400 font-bold">=</span>
                            <div className="relative">
                              <input
                                type="text"
                                aria-label="총액"
                                placeholder="총액"
                                value={formatWithCommas(tx.amount ?? '')}
                                onChange={(e) => onUpdateTx?.(accId, idx, 'amount', sanitizeNumericInput(e.target.value))}
                                className="w-28 pl-2 pr-5 py-1.5 text-xs text-right border border-blue-200 rounded focus:ring-1 focus:ring-blue-500 font-mono font-semibold bg-white"
                              />
                              <span className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[10px] text-slate-400 font-bold">
                                {srcSymbol}
                              </span>
                            </div>
                          </div>
                          <KoreanAmountHint amount={tx.amount} currency={srcCurrency} />
                        </div>
                      ) : isExchange ? (
                        <div>
                          <div className="flex items-center gap-1 justify-end">
                            <div className="relative">
                              <input
                                type="text"
                                aria-label="도착 수량"
                                placeholder="도착 수량"
                                value={formatWithCommas(tx.quantity ?? '')}
                                onChange={(e) => onUpdateTx?.(accId, idx, 'quantity', sanitizeNumericInput(e.target.value))}
                                className="w-20 pl-2 pr-5 py-1.5 text-xs text-right border border-teal-200 rounded focus:ring-1 focus:ring-teal-500 font-mono bg-white"
                              />
                              <span className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[10px] text-teal-600 font-bold">
                                {targetSymbol}
                              </span>
                            </div>
                            <span className="text-slate-400 font-bold">×</span>
                            <input
                              type="text"
                              aria-label="환율"
                              placeholder="환율"
                              value={formatWithCommas(tx.price ?? '')}
                              onChange={(e) => onUpdateTx?.(accId, idx, 'price', sanitizeNumericInput(e.target.value))}
                              className="w-20 px-2 py-1.5 text-xs text-right border border-teal-200 rounded focus:ring-1 focus:ring-teal-500 font-mono bg-white"
                            />
                            <span className="text-slate-400 font-bold">=</span>
                            <div className="relative">
                              <input
                                type="text"
                                aria-label="지불 총액"
                                placeholder="지불 총액"
                                value={formatWithCommas(tx.amount ?? '')}
                                onChange={(e) => onUpdateTx?.(accId, idx, 'amount', sanitizeNumericInput(e.target.value))}
                                className="w-28 pl-2 pr-5 py-1.5 text-xs text-right border border-teal-300 rounded focus:ring-1 focus:ring-teal-500 font-mono font-semibold bg-white"
                              />
                              <span className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[10px] text-slate-400 font-bold">
                                {srcSymbol}
                              </span>
                            </div>
                          </div>
                          <KoreanAmountHint amount={tx.amount} currency={srcCurrency} />
                        </div>
                      ) : (
                        <div>
                          <div className="relative">
                            <input
                              type="text"
                              aria-label="금액"
                              placeholder="금액"
                              value={formatWithCommas(tx.amount ?? '')}
                              onChange={(e) => onUpdateTx?.(accId, idx, 'amount', sanitizeNumericInput(e.target.value))}
                              className="w-full pl-2 pr-6 py-1.5 text-xs text-right border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 font-mono font-medium bg-white"
                            />
                            <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-400 font-bold">
                              {isTransfer ? '₩' : srcSymbol}
                            </span>
                          </div>
                          <KoreanAmountHint amount={tx.amount} currency={isTransfer ? 'KRW' : srcCurrency} />
                        </div>
                      )}
                    </td>

                    {/* 메모 */}
                    <td className="px-2 py-2">
                      <input
                        type="text"
                        aria-label="메모"
                        placeholder="메모 (선택)"
                        value={tx.memo || ''}
                        onChange={(e) => onUpdateTx?.(accId, idx, 'memo', e.target.value)}
                        className="w-full px-2 py-1.5 text-xs border border-slate-200 rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white"
                      />
                    </td>

                    {/* 동작 */}
                    <td className="px-2 py-2 text-center">
                      <button
                        type="button"
                        aria-label="삭제"
                        onClick={() => onRemoveTx?.(accId, idx)}
                        className="p-1.5 text-red-500 hover:bg-red-50 rounded transition-colors inline-flex items-center justify-center"
                        title="삭제"
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>

                  {/* 환전(EXCHANGE) 전용 하단 보조 줄 */}
                  {isExchange && (
                    <tr className="bg-teal-50/40">
                      <td colSpan="6" className="px-4 py-2">
                        <div className="flex flex-wrap items-center gap-3 text-xs">
                          <span className="font-bold text-teal-800">환전 도착 통화</span>
                          <select
                            aria-label="환전 도착 통화"
                            value={tx.target_asset_id ?? ''}
                            onChange={(e) => onUpdateTx?.(accId, idx, 'target_asset_id', e.target.value)}
                            className={`px-2.5 py-1 text-xs border rounded focus:ring-1 focus:ring-teal-500 bg-white font-medium ${
                              !tx.target_asset_id || isSameId(tx.asset_id, tx.target_asset_id)
                                ? 'border-amber-400 text-amber-700 bg-amber-50/40'
                                : 'border-teal-300 text-teal-900'
                            }`}
                          >
                            <option value="">-- 도착 통화 선택 --</option>
                            {eligibleExchangeTargets.map((a) => (
                              <option key={a.id} value={a.id}>
                                {formatAssetOptionLabel(a)}
                              </option>
                            ))}
                          </select>
                          <span className="text-[11px] text-teal-700 flex items-center gap-1">
                            <span>{srcCurrency}</span>
                            <ArrowRight size={12} />
                            <span className="font-semibold">{targetAsset ? targetCurrency : '?'}</span>
                            <span className="text-teal-600/80 ml-1">
                              (출발 통화에서 지불 총액을 차감하고, 도착 통화에 도착 수량을 가산합니다)
                            </span>
                          </span>
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
