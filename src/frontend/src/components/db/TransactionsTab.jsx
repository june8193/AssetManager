import React, { useState, useEffect } from 'react';
import { Plus, Edit2, Trash2, Check, Search, AlertTriangle, X, RotateCcw } from 'lucide-react';
import { dbService } from '../../services/dbService';
import { getApiErrorMessage } from '../../services/apiClient';
import { useMasking } from '../../contexts/MaskingContext';
import { useToast } from '../../contexts/ToastContext';
import { useConfirm } from '../../contexts/ConfirmContext';
import { PastTransactionWarningModal } from './PastTransactionWarningModal';
import SnapshotRecalculateModal from './SnapshotRecalculateModal';
import { formatWithCommas, formatKoreanAmount, getAmountInputMode } from '../../utils/formatters';
import { useResizableColumns } from '../../hooks/useResizableColumns';

const DRAFT_COLUMN_WIDTHS_STORAGE_KEY = 'assetmanager:transactions:draft-col-widths';
const LIST_COLUMN_WIDTHS_STORAGE_KEY = 'assetmanager:transactions:list-col-widths';

/**
 * 거래내역 상단/하단 테이블 공통 열 정의 (프로토타입 확정 스펙)
 */
const TRANSACTION_TABLE_COLUMNS = [
  { key: 'date', label: '날짜', defaultWidth: 132, minWidth: 118, align: 'left', resizable: true },
  { key: 'account', label: '계좌', defaultWidth: 240, minWidth: 160, align: 'left', resizable: true },
  { key: 'type', label: '유형', defaultWidth: 150, minWidth: 120, align: 'left', resizable: true },
  { key: 'asset', label: '자산', defaultWidth: 200, minWidth: 140, align: 'left', resizable: true },
  { key: 'quantity', label: '수량', defaultWidth: 120, minWidth: 90, align: 'right', resizable: true },
  { key: 'price', label: '단가/환율', defaultWidth: 125, minWidth: 95, align: 'right', resizable: true },
  { key: 'total_amount', label: '총액', defaultWidth: 155, minWidth: 120, align: 'right', resizable: true },
  { key: 'memo', label: '메모', defaultWidth: 170, minWidth: 110, align: 'left', resizable: true },
  { key: 'actions', label: '관리', defaultWidth: 56, minWidth: 48, align: 'right', resizable: false },
];
import {
  isCashAsset,
  isSameId,
  getExchangeDisplayMeta,
  formatAccountOptionText,
  isPastTransactionDate,
  createInitialDraftRow,
  createInlineEditRow,
  applyTransactionFieldChange,
  validateTransactionRow,
  serializeTransactionPayload,
  getTransactionBadgeProps,
  getTransactionDisplayInfo,
  getAllowedAssetsForType,
  isAmountOnlyType,
  TRANSACTION_TYPE_OPTIONS,
} from '../../utils/ledgerTransactionEngine';

/**
 * 환전(EXCHANGE) 보조 줄에 표시할 수식 요약 문자열을 생성합니다.
 *
 * @param {Object} row - 환전 거래 행
 * @param {Array} assets - 자산 마스터 목록
 * @returns {string} 포맷팅된 환전 수식 요약 문구
 */
const formatExchangeSummaryText = (row, assets) => {
  const { operator, srcCurrency, targetTicker } = getExchangeDisplayMeta(row, assets);
  return `요약: ${formatWithCommas(row.quantity) || '0'} ${targetTicker} ${operator} @ ${formatWithCommas(row.price) || '0'} = ${formatWithCommas(row.total_amount) || '0'} ${srcCurrency} (총 지불금액)`;
};

/**
 * 거래 유형에 따른 총액 입력 필드 스타일 클래스를 반환합니다.
 *
 * @param {string} type - 거래 유형
 * @returns {string} Tailwind 클래스 문자열
 */
const getTotalAmountInputClassName = (type) => {
  if (type === 'TRANSFER') {
    return 'border-purple-300 bg-purple-50/50 focus:ring-1 focus:ring-purple-500';
  }
  if (type === 'EXCHANGE') {
    return 'border-slate-300 bg-slate-100 text-slate-600 cursor-not-allowed';
  }
  return 'border-slate-300 bg-white focus:ring-1 focus:ring-blue-500';
};

/**
 * 금액 전용 거래의 수량·단가 셀에 표시하는 '-' 플레이스홀더입니다.
 *
 * @param {Object} props
 * @param {string} props.testId - 테스트 식별자
 */
const AmountDashCell = ({ testId }) => (
  <div data-testid={testId} className="text-center text-slate-400 font-mono text-xs py-1">
    -
  </div>
);

/**
 * 거래 총액 셀 하단에 원화(KRW) 한글 금액 보조 텍스트를 렌더링합니다.
 * 마스킹 활성화, 비원화 통화, 0원일 때는 아무것도 렌더링하지 않습니다.
 *
 * @param {Object} props
 * @param {number|string} props.amount - 거래 총액
 * @param {string} props.currency - 통화 코드
 * @param {boolean} props.isMasked - 마스킹 활성화 여부
 * @param {string} props.testId - 테스트 식별자
 */
const KoreanAmountSubtitle = ({ amount, currency, isMasked, testId }) => {
  const text = formatKoreanAmount(amount, { currency, isMasked });
  if (!text) return null;
  return (
    <div
      data-testid={testId}
      className="mt-0.5 text-[11px] font-normal font-sans text-slate-500 text-right truncate"
    >
      {text}
    </div>
  );
};

/**
 * 리사이즈 가능한 테이블 헤더 및 colgroup을 렌더링하는 공용 헬퍼 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {string} props.tableKey - 테이블 식별자 ('draft' | 'list')
 * @param {Object<string, number>} props.columnWidths - 열별 너비(px)
 * @param {string|null} props.resizingColumnKey - 현재 드래그 중인 열 키
 * @param {Function} props.onStartResize - 드래그 시작 핸들러
 * @param {string} props.headerRowClassName - thead tr 클래스명
 * @param {string} props.headerCellClassName - th 공통 클래스명
 */
const ResizableTableColumns = ({
  tableKey,
  columnWidths,
  resizingColumnKey,
  onStartResize,
  headerClassName = '',
  headerRowClassName,
  headerCellClassName,
}) => (
  <>
    <colgroup>
      {TRANSACTION_TABLE_COLUMNS.map((col) => (
        <col key={col.key} style={{ width: `${columnWidths[col.key]}px` }} />
      ))}
    </colgroup>
    <thead className={headerClassName}>
      <tr className={headerRowClassName}>
        {TRANSACTION_TABLE_COLUMNS.map((col) => (
          <th
            key={col.key}
            className={`relative select-none ${headerCellClassName} ${col.align === 'right' ? 'text-right' : ''}`}
          >
            <span className="block truncate">{col.label}</span>
            {col.resizable && (
              <div
                role="separator"
                aria-orientation="vertical"
                aria-label={`${col.label} 열 너비 조절`}
                data-testid={`resize-handle-${tableKey}-${col.key}`}
                onMouseDown={(e) => onStartResize(col.key, e)}
                className={`absolute top-0 right-0 h-full w-2 -mr-1 cursor-col-resize z-10 transition-colors ${
                  resizingColumnKey === col.key
                    ? 'bg-blue-500/80'
                    : 'hover:bg-blue-400/60'
                }`}
              />
            )}
          </th>
        ))}
      </tr>
    </thead>
  </>
);

/**
 * 테이블 열 너비 초기화 버튼 공용 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {string} props.testId - 테스트 식별자
 * @param {Function} props.onClick - 클릭 핸들러
 */
const ResetColumnWidthsButton = ({ testId, onClick }) => (
  <button
    type="button"
    data-testid={testId}
    onClick={onClick}
    className="px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-50 text-slate-600 text-xs font-medium rounded-lg shadow-sm flex items-center gap-1 transition-colors"
  >
    <RotateCcw size={13} />
    열 너비 초기화
  </button>
);

/**
 * 거래 내역 관리 탭 컴포넌트입니다.
 * 계좌별 거래(매수, 매도, 입출금 등) 내역을 조회하고 편집합니다.
 */
const TransactionsTab = () => {

  const [transactions, setTransactions] = useState([]); // 전체 거래 내역
  const [accounts, setAccounts] = useState([]);         // 계좌 목록 (필터 및 입력용)
  const [assets, setAssets] = useState([]);             // 자산 목록 (입력용)
  const [latestSnapshotDate, setLatestSnapshotDate] = useState(null); // 최신 스냅샷 기준일
  const [pendingPastAction, setPendingPastAction] = useState(null);   // 과거 거래 확인 모달 상태 ({ type, transactionDate, action })
  const [isRecalcModalOpen, setIsRecalcModalOpen] = useState(false); // 재계산 모달 상태
  const [loading, setLoading] = useState(true);         // 로딩 상태

  const [error, setError] = useState(null);             // 데이터 로딩 에러 상태
  const [editingId, setEditingId] = useState(null);     // 수정 중인 거래 ID
  const [accountFilter, setAccountFilter] = useState('all'); // 계좌 필터 상태
  const [editFormData, setEditFormData] = useState({
    account_id: '',
    target_account_id: '',
    asset_id: '',
    target_asset_id: '',
    transaction_date: '',
    type: 'BUY',
    quantity: '0',
    price: '0',
    total_amount: '0',
    currency: 'KRW',
    exchange_rate: null,
    memo: ''
  });

  const { isMasked, maskValue } = useMasking();
  const { toast } = useToast();
  const { confirm } = useConfirm();
  
  // 신규 거래 다중 입력 시트 행 배열 상태
  const [draftRows, setDraftRows] = useState([]);

  // 상단/하단 테이블별 독립적인 열 너비 상태 관리
  const {
    columnWidths: draftColumnWidths,
    totalWidth: draftTotalWidth,
    resizingColumnKey: draftResizingKey,
    startResize: startDraftResize,
    resetColumnWidths: resetDraftColumnWidths,
  } = useResizableColumns(TRANSACTION_TABLE_COLUMNS, DRAFT_COLUMN_WIDTHS_STORAGE_KEY);

  const {
    columnWidths: listColumnWidths,
    totalWidth: listTotalWidth,
    resizingColumnKey: listResizingKey,
    startResize: startListResize,
    resetColumnWidths: resetListColumnWidths,
  } = useResizableColumns(TRANSACTION_TABLE_COLUMNS, LIST_COLUMN_WIDTHS_STORAGE_KEY);

  /**
   * 서버에서 거래, 계좌, 자산, 최신 스냅샷 데이터를 병렬로 가져옵니다.
   */
  const fetchData = async () => {
    try {
      setLoading(true);
      setError(null);
      const [txData, accData, assetData, snapData] = await Promise.all([
        dbService.getTransactions(),
        dbService.getAccounts(),
        dbService.getAssets(),
        dbService.getLatestSnapshotDate().catch(() => null),
      ]);

      setTransactions(txData);
      setAccounts(accData);
      setAssets(assetData);
      setLatestSnapshotDate(snapData?.latest_date || null);

      setDraftRows(prev => {
        if (prev.length === 0) {
          const defaultAcc = accountFilter !== 'all' ? accountFilter : (accData[0]?.id || '');
          return [createInitialDraftRow({ accounts: accData, assets: assetData, defaultAccountId: defaultAcc })];
        }
        return prev;
      });
    } catch (err) {
      console.error('거래 데이터 로딩 오류:', err);
      setError(getApiErrorMessage(err, '거래 내역을 불러오는데 실패했습니다. 서버 상태나 DB 스키마를 확인해주세요.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  /**
   * 계좌 필터 변경 핸들러
   * (기본 초기 행 1줄만 있고 수정되지 않은 상태이면 해당 계좌를 자동 반영)
   */
  const handleAccountFilterChange = (newFilter) => {
    setAccountFilter(newFilter);
    if (newFilter !== 'all') {
      setDraftRows(prev => {
        if (prev.length === 1 && prev[0].quantity === '0' && (!prev[0].memo || prev[0].memo === '') && prev[0].total_amount === '0') {
          return [{
            ...prev[0],
            account_id: newFilter
          }];
        }
        return prev;
      });
    }
  };

  /**
   * 다중 입력 시트에 새 행을 추가합니다.
   * 직전 행(또는 파라미터 행)의 날짜와 계좌를 계승합니다.
   *
   * @param {Object|null} baseRow - 날짜와 계좌를 계승할 기준 행
   */
  const handleAddDraftRow = (baseRow = null) => {
    const base = baseRow || (draftRows.length > 0 ? draftRows[draftRows.length - 1] : null);
    const defaultAcc = accountFilter !== 'all' ? accountFilter : '';
    const newRow = createInitialDraftRow({ accounts, assets, baseRow: base, defaultAccountId: defaultAcc });
    setDraftRows(prev => [...prev, newRow]);
  };

  /**
   * 다중 입력 시트의 특정 행을 삭제합니다.
   * 2개 이상이면 행을 삭제하고, 1개뿐이면 기본값으로 초기화합니다.
   *
   * @param {string} tempId - 삭제할 행의 고유 식별자
   */
  const handleDeleteDraftRow = (tempId) => {
    if (draftRows.length > 1) {
      setDraftRows(prev => prev.filter(r => r.tempId !== tempId));
    } else {
      const defaultAcc = accountFilter !== 'all' ? accountFilter : '';
      setDraftRows([createInitialDraftRow({ accounts, assets, defaultAccountId: defaultAcc })]);
    }
  };

  /**
   * 다중 입력 시트의 행 필드 변경 핸들러
   *
   * @param {string} tempId - 변경할 행 ID
   * @param {string} name - 필드 이름
   * @param {string} value - 새 입력값
   */
  const handleDraftRowChange = (tempId, name, value) => {
    setDraftRows((prev) =>
      prev.map((row) =>
        row.tempId === tempId
          ? applyTransactionFieldChange(row, name, value, { accounts, assets })
          : row
      )
    );
  };

  /**
   * 다중 거래 내역 원자적 일괄 등록(Bulk API) 실행
   */
  const executeBulkSubmit = async () => {
    const payload = {
      transactions: draftRows.map((row) => serializeTransactionPayload(row, assets)),
    };

    try {
      await dbService.bulkCreateTransactions(payload);
      fetchData();
      const defaultAcc = accountFilter !== 'all' ? accountFilter : '';
      setDraftRows([createInitialDraftRow({ accounts, assets, defaultAccountId: defaultAcc })]);
    } catch (err) {
      console.error('거래 내역 일괄 등록 오류:', err);
      toast.error(err.message || '다중 거래 내역 일괄 등록에 실패했습니다.');
    }
  };

  /**
   * 일괄 등록 버튼 클릭 핸들러 (유효성 검사 및 과거 스냅샷 가드 1회 통합 적용)
   */
  const handleBulkSubmit = () => {
    for (let i = 0; i < draftRows.length; i++) {
      const validation = validateTransactionRow(draftRows[i], i);
      if (!validation.isValid) {
        toast.warning(validation.errorMessage);
        return;
      }
    }

    const pastRows = draftRows.filter(r => isPastTransactionDate(r.transaction_date, latestSnapshotDate));
    if (pastRows.length > 0) {
      const earliestDate = pastRows.reduce((earliest, r) => r.transaction_date < earliest ? r.transaction_date : earliest, pastRows[0].transaction_date);
      setPendingPastAction({
        type: '일괄 등록',
        transactionDate: earliestDate,
        action: () => executeBulkSubmit()
      });
      return;
    }

    executeBulkSubmit();
  };

/**
   * 하단 테이블 행 인라인 수정 모드 진입
   *
   * @param {Object} tx - 수정 대상 거래 객체
   */
  const handleStartInlineEdit = (tx) => {
    setEditingId(tx.id);
    setEditFormData(createInlineEditRow(tx, { accounts, assets, transactions }));
  };

  /**
   * 인라인 편집 필드 변경 핸들러
   *
   * @param {string} name - 필드 이름
   * @param {string} value - 새 입력값
   */
  const handleInlineInputChange = (name, value) => {
    setEditFormData((prev) => applyTransactionFieldChange(prev, name, value, { accounts, assets }));
  };

  /**
   * 인라인 수정 PUT API 요청 실행
   */
  const executeInlineSubmit = async () => {
    if (!editingId) return;
    const validation = validateTransactionRow(editFormData);
    if (!validation.isValid) {
      toast.warning(validation.errorMessage);
      return;
    }

    const payload = serializeTransactionPayload(editFormData, assets);

    try {
      await dbService.updateTransaction(editingId, payload);
      fetchData();
      setEditingId(null);
    } catch (err) {
      console.error('인라인 거래 수정 오류:', err);
      toast.error(err.message || '거래 내역 수정에 실패했습니다.');
    }
  };

  /**
   * 인라인 수정 저장 (과거 스냅샷 가드 적용)
   */
  const handleInlineSave = async () => {
    if (!editingId) return;
    const originalTx = transactions.find(t => isSameId(t.id, editingId));
    const isTargetPast = isPastTransactionDate(editFormData.transaction_date, latestSnapshotDate);
    const isOriginalPast = isPastTransactionDate(originalTx?.transaction_date, latestSnapshotDate);

    if (isTargetPast || isOriginalPast) {
      setPendingPastAction({
        type: '수정',
        transactionDate: editFormData.transaction_date,
        action: () => executeInlineSubmit()
      });
      return;
    }
    await executeInlineSubmit();
  };

  /**
   * 인라인 수정 취소
   */
  const handleInlineCancel = () => {
    setEditingId(null);
  };

  /**
   * 인라인 입력 필드 키보드 단축키 (Enter: 저장, Esc: 취소)
   */
  const handleInlineKeyDown = (e) => {
    if (e.key === 'Enter') {
      // 한국어 IME 조합 중(Chrome/Firefox: isComposing, Safari WebKit #165004: keyCode 229) 조합 확정을 방해하지 않고 조기 저장만 차단
      if (e.isComposing || e.nativeEvent?.isComposing || e.keyCode === 229) {
        return;
      }
      e.preventDefault();
      handleInlineSave();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      handleInlineCancel();
    }
  };

  /**
   * 실제 거래 삭제 API 호출 실행
   */
  const executeDelete = async (id) => {
    try {
      await dbService.deleteTransaction(id);
      fetchData();
    } catch (error) {
      console.error('거래 내역 삭제 오류:', error);
    }
  };

  /**
   * 거래 내역 삭제 핸들러 (과거 스냅샷 가드 적용)
   */
  const handleDelete = async (id) => {
    const targetTx = transactions.find((t) => t.id === id);
    const isTargetPast = isPastTransactionDate(targetTx?.transaction_date, latestSnapshotDate);

    if (isTargetPast) {
      setPendingPastAction({
        type: '삭제',
        transactionDate: targetTx.transaction_date,
        action: () => executeDelete(id)
      });
      return;
    }

    const confirmed = await confirm({
      title: '거래 내역 삭제',
      message: '정말 삭제하시겠습니까?',
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) return;
    await executeDelete(id);
  };

  if (loading) return <div className="p-8 text-center text-slate-500">데이터를 불러오는 중입니다...</div>;

  // 선택된 계좌 필터에 따른 목록 필터링
  const filteredTransactions = accountFilter === 'all' 
    ? transactions 
    : transactions.filter(tx => isSameId(tx.account_id, accountFilter));

  return (
    <div className="p-6">
      {error && (
        <div className="mb-6 bg-red-50 border border-red-200 rounded-xl p-4 flex items-start gap-3 text-red-700">
          <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5 animate-pulse" />
          <div>
            <h4 className="font-semibold text-sm">데이터 로딩 오류</h4>
            <p className="text-sm mt-0.5">{error}</p>
          </div>
        </div>
      )}

      {/* 필터 영역 */}
      <div className="mb-6 flex items-center gap-4 bg-slate-50 p-4 rounded-xl border border-slate-200">
        <div className="flex items-center gap-2">
          <Search size={16} className="text-slate-400" />
          <span className="text-sm font-medium text-slate-700">계좌 필터:</span>
        </div>
        <select
          value={accountFilter}
          onChange={(e) => handleAccountFilterChange(e.target.value)}
          className="px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
        >
          <option value="all">전체 계좌</option>
          {accounts.map(acc => (
            <option key={acc.id} value={acc.id}>
              {formatAccountOptionText(acc)}
            </option>
          ))}
        </select>
      </div>

      {/* 상단 신규 거래 다중 입력 시트 영역 */}
      <div className="mb-8 bg-slate-50 p-6 rounded-xl border border-slate-200">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-slate-700 flex items-center gap-2">
            <Plus size={16} />
            신규 거래 다중 입력
          </h3>
          <div className="flex items-center gap-2">
            <ResetColumnWidthsButton
              testId="draft-reset-col-widths-btn"
              onClick={resetDraftColumnWidths}
            />
            <button
              type="button"
              data-testid="draft-add-row-btn"
              onClick={() => handleAddDraftRow()}
              className="px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg shadow-sm flex items-center gap-1 transition-colors"
            >
              <Plus size={14} />
              행 추가
            </button>
            <button
              type="button"
              data-testid="draft-bulk-submit-btn"
              onClick={handleBulkSubmit}
              className="px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg shadow-sm flex items-center gap-1.5 transition-colors"
            >
              <Check size={14} />
              일괄 등록 ({draftRows.length}건)
            </button>
          </div>
        </div>

        <div className="overflow-x-auto bg-white rounded-lg border border-slate-200">
          <table
            data-testid="draft-transactions-table"
            className="w-full table-fixed text-left border-collapse"
            style={{ minWidth: `${draftTotalWidth}px` }}
          >
            <ResizableTableColumns
              tableKey="draft"
              columnWidths={draftColumnWidths}
              resizingColumnKey={draftResizingKey}
              onStartResize={startDraftResize}
              headerRowClassName="bg-slate-100/70 border-b border-slate-200 text-[11px] font-semibold text-slate-600 uppercase tracking-wider"
              headerCellClassName="px-3 py-2.5"
            />
            <tbody className="divide-y divide-slate-100">
              {draftRows.map((row, index) => {
                const isDraftAmountOnly = isAmountOnlyType(row.type);

                return (
                  <React.Fragment key={row.tempId}>
                    <tr className="hover:bg-slate-50/50 transition-colors">
                      <td className="px-2 py-2">
                        <input
                          type="date"
                          name="transaction_date"
                          data-testid={`draft-date-input-${index}`}
                          value={row.transaction_date}
                          onChange={(e) => handleDraftRowChange(row.tempId, 'transaction_date', e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        />
                      </td>
                      <td className="px-2 py-2">
                        <select
                          name="account_id"
                          data-testid={`draft-account-select-${index}`}
                          value={row.account_id}
                          onChange={(e) => handleDraftRowChange(row.tempId, 'account_id', e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {accounts.map(acc => (
                            <option key={acc.id} value={acc.id}>
                              {formatAccountOptionText(acc)}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-2 py-2">
                        <select
                          name="type"
                          data-testid={`draft-type-select-${index}`}
                          value={row.type}
                          onChange={(e) => handleDraftRowChange(row.tempId, 'type', e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white font-semibold outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {TRANSACTION_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-2 py-2">
                        <select
                          name="asset_id"
                          data-testid={`draft-asset-select-${index}`}
                          value={row.asset_id}
                          onChange={(e) => handleDraftRowChange(row.tempId, 'asset_id', e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {getAllowedAssetsForType(row.type, assets).map(asset => (
                            <option key={asset.id} value={asset.id}>
                              {asset.ticker} ({asset.name})
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-2 py-2 text-right">
                        {isDraftAmountOnly ? (
                          <AmountDashCell testId={`draft-quantity-dash-${index}`} />
                        ) : (
                          <input
                            type="text"
                            name="quantity"
                            inputMode="decimal"
                            enterKeyHint="next"
                            data-testid={`draft-quantity-input-${index}`}
                            value={formatWithCommas(row.quantity)}
                            onChange={(e) => handleDraftRowChange(row.tempId, 'quantity', e.target.value.replace(/,/g, ''))}
                            className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white text-right font-mono outline-none focus:ring-1 focus:ring-blue-500"
                          />
                        )}
                      </td>
                      <td className="px-2 py-2 text-right">
                        {isDraftAmountOnly ? (
                          <AmountDashCell testId={`draft-price-dash-${index}`} />
                        ) : (
                          <input
                            type="text"
                            name="price"
                            inputMode="decimal"
                            enterKeyHint="next"
                            data-testid={`draft-price-input-${index}`}
                            value={formatWithCommas(row.price)}
                            onChange={(e) => handleDraftRowChange(row.tempId, 'price', e.target.value.replace(/,/g, ''))}
                            className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white text-right font-mono outline-none focus:ring-1 focus:ring-blue-500"
                          />
                        )}
                      </td>
                      <td className="px-2 py-2 text-right">
                        <input
                          type="text"
                          name="total_amount"
                          inputMode={getAmountInputMode(row.currency)}
                          enterKeyHint="next"
                          data-testid={`draft-total-input-${index}`}
                          value={formatWithCommas(row.total_amount)}
                          readOnly={row.type === 'EXCHANGE'}
                          onChange={(e) => handleDraftRowChange(row.tempId, 'total_amount', e.target.value.replace(/,/g, ''))}
                          className={`w-full px-2 py-1 text-xs border rounded text-right font-mono font-bold outline-none ${getTotalAmountInputClassName(row.type)}`}
                        />
                        <KoreanAmountSubtitle
                          amount={row.total_amount}
                          currency={row.currency}
                          isMasked={isMasked}
                          testId={`draft-total-korean-${index}`}
                        />
                      </td>
                      <td className="px-2 py-2">
                        <input
                          type="text"
                          name="memo"
                          data-testid={`draft-memo-input-${index}`}
                          value={row.memo || ''}
                          placeholder="메모 입력 (Enter: 행 추가)"
                          onChange={(e) => handleDraftRowChange(row.tempId, 'memo', e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              // 한국어 IME 조합 중(Chrome/Firefox: isComposing, Safari WebKit #165004: keyCode 229) 조합 확정을 방해하지 않고 조기 행 추가만 차단
                              if (e.isComposing || e.nativeEvent?.isComposing || e.keyCode === 229) {
                                return;
                              }
                              e.preventDefault();
                              handleAddDraftRow(row);
                            }
                          }}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        />
                        <span data-testid={`draft-currency-${index}`} className="hidden">{row.currency}</span>
                      </td>
                      <td className="px-2 py-2 text-right">
                        <button
                          type="button"
                          data-testid={`draft-delete-btn-${index}`}
                          onClick={() => handleDeleteDraftRow(row.tempId)}
                          aria-label="행 삭제"
                          title="행 삭제"
                          className="p-1.5 text-slate-400 hover:text-red-600 rounded transition-colors"
                        >
                          <Trash2 size={15} />
                        </button>
                      </td>
                    </tr>
                    {row.type === 'TRANSFER' && (
                      <tr
                        data-testid={`draft-subrow-transfer-${index}`}
                        className="bg-purple-50/70 border-b border-purple-200"
                      >
                        <td colSpan={9} className="px-4 py-2">
                          <div className="flex items-center gap-3 text-xs text-purple-900 font-medium flex-wrap">
                            <span>↳ [이체 상세 설정] 도착 계좌:</span>
                            <select
                              name="target_account_id"
                              data-testid={`draft-target-account-select-${index}`}
                              value={row.target_account_id}
                              onChange={(e) => handleDraftRowChange(row.tempId, 'target_account_id', e.target.value)}
                              className="px-2 py-1 bg-white border border-purple-300 rounded text-xs text-purple-900 font-normal outline-none focus:ring-1 focus:ring-purple-500"
                            >
                              {accounts.map(acc => (
                                <option key={acc.id} value={acc.id} disabled={isSameId(acc.id, row.account_id)}>
                                  {formatAccountOptionText(acc)} {isSameId(acc.id, row.account_id) ? '(출발 계좌)' : ''}
                                </option>
                              ))}
                            </select>
                            <span className="text-[11px] text-purple-600">
                              * 수량/단가 대신 이체 금액(총액)만 입력받습니다.
                            </span>
                          </div>
                        </td>
                      </tr>
                    )}
                    {row.type === 'EXCHANGE' && (
                      <tr
                        data-testid={`draft-subrow-exchange-${index}`}
                        className="bg-emerald-50/70 border-b border-emerald-200"
                      >
                        <td colSpan={9} className="px-4 py-2">
                          <div className="flex items-center gap-3 text-xs text-emerald-900 font-medium flex-wrap">
                            <span>↳ [환전 상세 설정] 도착 통화:</span>
                            <select
                              name="target_asset_id"
                              data-testid={`draft-target-asset-select-${index}`}
                              value={row.target_asset_id}
                              onChange={(e) => handleDraftRowChange(row.tempId, 'target_asset_id', e.target.value)}
                              className="px-2 py-1 bg-white border border-emerald-300 rounded text-xs text-emerald-900 font-normal outline-none focus:ring-1 focus:ring-emerald-500"
                            >
                              {assets
                                .filter(asset => isCashAsset(asset) && !isSameId(asset.id, row.asset_id))
                                .map(asset => (
                                  <option key={asset.id} value={asset.id}>
                                    {asset.ticker} ({asset.name})
                                  </option>
                                ))}
                            </select>
                            <span className="text-xs text-emerald-700 font-mono">
                              {formatExchangeSummaryText(row, assets)}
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

{/* 데이터 테이블 영역 */}
      <div className="flex justify-end mb-3">
        <ResetColumnWidthsButton
          testId="list-reset-col-widths-btn"
          onClick={resetListColumnWidths}
        />
      </div>
      <div
        tabIndex={0}
        role="region"
        aria-label="거래 내역 목록 테이블"
        className="max-h-[560px] overflow-auto rounded-lg border border-slate-200/80"
      >
        <table
          data-testid="transactions-list-table"
          className="w-full table-fixed text-left border-separate border-spacing-0"
          style={{ minWidth: `${listTotalWidth}px` }}
        >
          <ResizableTableColumns
            tableKey="list"
            columnWidths={listColumnWidths}
            resizingColumnKey={listResizingKey}
            onStartResize={startListResize}
            headerClassName="sticky top-0 z-10 bg-slate-50"
            headerRowClassName="bg-slate-50"
            headerCellClassName="border-b border-slate-200 px-3 py-2.5 text-xs font-semibold text-slate-600 uppercase tracking-wider"
          />
          <tbody>
            {filteredTransactions.map((tx) => {
              const isEditing = isSameId(editingId, tx.id);

              if (isEditing) {
                const isInlineAmountOnly = isAmountOnlyType(editFormData.type);

                return (
                  <React.Fragment key={tx.id}>
                    <tr
                      data-testid={`inline-edit-row-${tx.id}`}
                      className="bg-blue-50/40"
                    >
                      <td className="border-y-2 border-blue-300 px-2 py-2">
                        <input
                          type="date"
                          name="transaction_date"
                          data-testid="inline-date-input"
                          value={editFormData.transaction_date}
                          onChange={(e) => handleInlineInputChange('transaction_date', e.target.value)}
                          onKeyDown={handleInlineKeyDown}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        />
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2">
                        <select
                          name="account_id"
                          data-testid="inline-account-select"
                          value={editFormData.account_id}
                          onChange={(e) => handleInlineInputChange('account_id', e.target.value)}
                          onKeyDown={handleInlineKeyDown}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {accounts.map(acc => (
                            <option key={acc.id} value={acc.id}>
                              {formatAccountOptionText(acc)}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2">
                        <select
                          name="type"
                          data-testid="inline-type-select"
                          value={editFormData.type}
                          onChange={(e) => handleInlineInputChange('type', e.target.value)}
                          onKeyDown={handleInlineKeyDown}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white font-semibold outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {editFormData.type === 'INITIAL_BALANCE' && (
                            <option value="INITIAL_BALANCE">초기 잔고 (INITIAL_BALANCE)</option>
                          )}
                          {TRANSACTION_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2">
                        <select
                          name="asset_id"
                          data-testid="inline-asset-select"
                          value={editFormData.asset_id}
                          onChange={(e) => handleInlineInputChange('asset_id', e.target.value)}
                          onKeyDown={handleInlineKeyDown}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        >
                          {getAllowedAssetsForType(editFormData.type, assets).map(asset => (
                            <option key={asset.id} value={asset.id}>
                              {asset.ticker} ({asset.name})
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2 text-right">
                        {isInlineAmountOnly ? (
                          <AmountDashCell testId="inline-quantity-dash" />
                        ) : (
                          <input
                            type="text"
                            name="quantity"
                            inputMode="decimal"
                            enterKeyHint="done"
                            data-testid="inline-quantity-input"
                            value={formatWithCommas(editFormData.quantity)}
                            onChange={(e) => handleInlineInputChange('quantity', e.target.value.replace(/,/g, ''))}
                            onKeyDown={handleInlineKeyDown}
                            className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white text-right font-mono tabular-nums outline-none focus:ring-1 focus:ring-blue-500"
                          />
                        )}
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2 text-right">
                        {isInlineAmountOnly ? (
                          <AmountDashCell testId="inline-price-dash" />
                        ) : (
                          <input
                            type="text"
                            name="price"
                            inputMode="decimal"
                            enterKeyHint="done"
                            data-testid="inline-price-input"
                            value={formatWithCommas(editFormData.price)}
                            onChange={(e) => handleInlineInputChange('price', e.target.value.replace(/,/g, ''))}
                            onKeyDown={handleInlineKeyDown}
                            className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white text-right font-mono tabular-nums outline-none focus:ring-1 focus:ring-blue-500"
                          />
                        )}
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2 text-right">
                        <input
                          type="text"
                          name="total_amount"
                          inputMode={getAmountInputMode(editFormData.currency)}
                          enterKeyHint="done"
                          data-testid="inline-total-input"
                          value={formatWithCommas(editFormData.total_amount)}
                          readOnly={editFormData.type === 'EXCHANGE'}
                          onChange={(e) => handleInlineInputChange('total_amount', e.target.value.replace(/,/g, ''))}
                          onKeyDown={handleInlineKeyDown}
                          className={`w-full px-2 py-1 text-xs border rounded text-right font-mono tabular-nums font-bold outline-none ${getTotalAmountInputClassName(editFormData.type)}`}
                        />
                        <KoreanAmountSubtitle
                          amount={editFormData.total_amount}
                          currency={editFormData.currency}
                          isMasked={isMasked}
                          testId="inline-total-korean"
                        />
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2">
                        <input
                          type="text"
                          name="memo"
                          data-testid="inline-memo-input"
                          value={editFormData.memo || ''}
                          placeholder="메모 입력"
                          onChange={(e) => handleInlineInputChange('memo', e.target.value)}
                          onKeyDown={handleInlineKeyDown}
                          className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white outline-none focus:ring-1 focus:ring-blue-500"
                        />
                      </td>
                      <td className="border-y-2 border-blue-300 px-2 py-2 text-right">
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={handleInlineSave}
                            aria-label="인라인 저장"
                            title="인라인 저장"
                            className="p-1.5 text-white bg-blue-600 hover:bg-blue-700 rounded transition-colors shadow-sm"
                          >
                            <Check size={14} />
                          </button>
                          <button
                            type="button"
                            onClick={handleInlineCancel}
                            aria-label="인라인 취소"
                            title="인라인 취소"
                            className="p-1.5 text-slate-600 bg-slate-200 hover:bg-slate-300 rounded transition-colors"
                          >
                            <X size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                    {editFormData.type === 'TRANSFER' && (
                      <tr
                        data-testid="inline-subrow-transfer"
                        className="bg-purple-50/70"
                      >
                        <td colSpan={9} className="border-b-2 border-purple-300 px-4 py-2">
                          <div className="flex items-center gap-3 text-xs text-purple-900 font-medium flex-wrap">
                            <span>↳ [이체 상세 설정] 도착 계좌:</span>
                            <select
                              name="target_account_id"
                              data-testid="inline-target-account-select"
                              value={editFormData.target_account_id}
                              onChange={(e) => handleInlineInputChange('target_account_id', e.target.value)}
                              onKeyDown={handleInlineKeyDown}
                              className="px-2 py-1 bg-white border border-purple-300 rounded text-xs text-purple-900 font-normal outline-none focus:ring-1 focus:ring-purple-500"
                            >
                              {accounts.map(acc => (
                                <option key={acc.id} value={acc.id} disabled={isSameId(acc.id, editFormData.account_id)}>
                                  {formatAccountOptionText(acc)} {isSameId(acc.id, editFormData.account_id) ? '(출발 계좌)' : ''}
                                </option>
                              ))}
                            </select>
                            <span className="text-[11px] text-purple-600">
                              * 수량/단가 대신 이체 금액(총액)만 입력받습니다.
                            </span>
                          </div>
                        </td>
                      </tr>
                    )}
                    {editFormData.type === 'EXCHANGE' && (
                      <tr
                        data-testid="inline-subrow-exchange"
                        className="bg-emerald-50/70"
                      >
                        <td colSpan={9} className="border-b-2 border-emerald-300 px-4 py-2">
                          <div className="flex items-center gap-3 text-xs text-emerald-900 font-medium flex-wrap">
                            <span>↳ [환전 상세 설정] 도착 통화:</span>
                            <select
                              name="target_asset_id"
                              data-testid="inline-target-asset-select"
                              value={editFormData.target_asset_id}
                              onChange={(e) => handleInlineInputChange('target_asset_id', e.target.value)}
                              onKeyDown={handleInlineKeyDown}
                              className="px-2 py-1 bg-white border border-emerald-300 rounded text-xs text-emerald-900 font-normal outline-none focus:ring-1 focus:ring-emerald-500"
                            >
                              {assets.filter(isCashAsset).map(asset => (
                                <option key={asset.id} value={asset.id} disabled={isSameId(asset.id, editFormData.asset_id)}>
                                  {asset.ticker} ({asset.name})
                                </option>
                              ))}
                            </select>
                            <span className="text-xs text-emerald-700 font-mono">
                              {formatExchangeSummaryText(editFormData, assets)}
                            </span>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              }

              // 읽기 전용 행
              const {
                isExchangeTx,
                isTransferTx,
                account: currentAccount,
                tickerDisplay,
                nameDisplay,
                safeQuantity,
                safePrice,
                safeTotal,
                transferCounterpart,
              } = getTransactionDisplayInfo(tx, { accounts, assets, transactions });

              const badgeProps = getTransactionBadgeProps(tx.type, 'desktop');
              const currentAccountName = currentAccount ? currentAccount.name : tx.account_id;

              const counterpartElement = transferCounterpart ? (
                <span className="ml-1.5 text-xs text-purple-600 font-semibold">
                  {transferCounterpart.arrow} {transferCounterpart.accountName}
                </span>
              ) : null;

              return (
                <tr
                  key={tx.id}
                  data-testid={`tx-row-${tx.id}`}
                  onDoubleClick={() => handleStartInlineEdit(tx)}
                  className="hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm font-mono tabular-nums text-slate-500 whitespace-nowrap">{tx.transaction_date}</td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm text-slate-700">
                    {currentAccountName}
                    {counterpartElement}
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm">
                    <div className="flex items-center gap-1.5">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${badgeProps.style}`}>
                        {badgeProps.label}
                      </span>
                      {isTransferTx && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-purple-100 text-purple-700 border border-purple-200">
                          이체
                        </span>
                      )}
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        tx.source === 'AUTO_KIWOOM' 
                          ? 'bg-emerald-100 text-emerald-700' 
                          : 'bg-indigo-100 text-indigo-700'
                      }`}>
                        {tx.source === 'AUTO_KIWOOM' ? '키움자동' : '수동입력'}
                      </span>
                    </div>
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm">
                    <div className="font-bold text-slate-900">{tickerDisplay}</div>
                    <div className="text-xs text-slate-500">{nameDisplay}</div>
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm text-right font-mono tabular-nums">{maskValue(safeQuantity.toLocaleString())}</td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm text-right font-mono tabular-nums text-slate-500">
                    {isExchangeTx 
                      ? `@ ${maskValue(((tx.exchange_rate !== undefined && tx.exchange_rate !== null) ? tx.exchange_rate : safePrice).toLocaleString())}`
                      : `${maskValue(safePrice.toLocaleString())} ${tx.currency}`}
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm text-right font-bold font-mono tabular-nums">
                    <div>{maskValue(safeTotal.toLocaleString())} {tx.currency}</div>
                    <KoreanAmountSubtitle
                      amount={safeTotal}
                      currency={tx.currency}
                      isMasked={isMasked}
                      testId={`tx-total-korean-${tx.id}`}
                    />
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-sm text-slate-600 truncate" title={tx.memo || ''}>
                    {tx.memo || '-'}
                  </td>
                  <td className="border-b border-slate-100 px-3 py-2.5 text-right">
                    <div className="flex justify-end gap-2">
                      <button
                        onClick={() => handleStartInlineEdit(tx)}
                        className="p-1 text-slate-400 hover:text-blue-600 transition-colors"
                        title="수정"
                        aria-label="수정"
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        onClick={() => handleDelete(tx.id)}
                        className="p-1 text-slate-400 hover:text-red-600 transition-colors"
                        title="삭제"
                        aria-label="삭제"
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {filteredTransactions.length === 0 && (
          <div className="py-12 text-center text-slate-400 text-sm">거래 내역이 없습니다.</div>
        )}
      </div>

      {/* 과거 거래 스냅샷 정합성 경고 모달 */}
      <PastTransactionWarningModal
        isOpen={!!pendingPastAction}
        title={`과거 거래 ${pendingPastAction?.type || ''} 확인`}
        actionType={pendingPastAction?.type || '조작'}
        transactionDate={pendingPastAction?.transactionDate || ''}
        latestSnapshotDate={latestSnapshotDate || ''}
        onOpenRecalculate={() => {
          setPendingPastAction(null);
          setIsRecalcModalOpen(true);
        }}
        onConfirm={async () => {
          const action = pendingPastAction?.action;
          setPendingPastAction(null);
          if (action) await action();
        }}
        onCancel={() => setPendingPastAction(null)}
      />

      {/* 스냅샷 일괄 재계산 모달 */}
      <SnapshotRecalculateModal
        isOpen={isRecalcModalOpen}
        accounts={accounts}
        onClose={() => setIsRecalcModalOpen(false)}
        onSuccess={fetchData}
      />
    </div>

  );

};

export default TransactionsTab;

