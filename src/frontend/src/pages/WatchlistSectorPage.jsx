import React, { useState, useEffect, useId } from 'react';
import {
  Search, Plus, Trash2, Edit3, Globe, FolderPlus,
  Loader2, Check, X, BookOpen
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { apiClient, getApiErrorMessage } from '../services/apiClient';
import { useConfirm } from '../contexts/ConfirmContext';
import { useToast } from '../contexts/ToastContext';
import NativeDialog from '../components/NativeDialog';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';

const WatchlistSectorPage = () => {
  const sectorModalTitleId = useId();
  const { confirm } = useConfirm();
  const { toast } = useToast();
  const [country, setCountry] = useState('KR'); // 'KR' | 'US'
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState('');

  // 데이터 목록 상태
  const [watchlist, setWatchlist] = useState([]);
  const [sectors, setSectors] = useState([]);
  const [loadingWatchlist, setLoadingWatchlist] = useState(false);
  const [loadingSectors, setLoadingSectors] = useState(false);

  // 모달 및 팝업 상태
  const [selectedStockForSector, setSelectedStockForSector] = useState(null); // { stock_code, stock_name }
  const [selectedTargetSectorId, setSelectedTargetSectorId] = useState('');
  const [isAddingStockToSector, setIsAddingStockToSector] = useState(false);
  
  // 섹터 생성 & 수정 상태
  const [newSectorName, setNewSectorName] = useState('');
  const [isCreatingSector, setIsCreatingSector] = useState(false);
  const [editingSectorId, setEditingSectorId] = useState(null);
  const [editingSectorName, setEditingSectorName] = useState('');
  const [isUpdatingSector, setIsUpdatingSector] = useState(false);

  const showAlert = (text, type = 'success') => {
    if (type === 'error') {
      toast.error(text);
    } else {
      toast.success(text);
    }
  };

  // 1. 관심종목 목록 가져오기
  const fetchWatchlist = async () => {
    setLoadingWatchlist(true);
    try {
      const data = await apiClient.get('/api/watchlist', { country });
      setWatchlist(data);
    } catch (err) {
      console.error(err);
      showAlert(getApiErrorMessage(err, '관심종목을 가져오는 데 실패했습니다.'), 'error');
    } finally {
      setLoadingWatchlist(false);
    }
  };

  // 2. 커스텀 섹터 목록 가져오기
  const fetchSectors = async () => {
    setLoadingSectors(true);
    try {
      const data = await apiClient.get('/api/sector/custom', { country });
      setSectors(data);
    } catch (err) {
      console.error(err);
      showAlert(getApiErrorMessage(err, '커스텀 섹터 목록을 가져오는 데 실패했습니다.'), 'error');
    } finally {
      setLoadingSectors(false);
    }
  };

  // 데이터 로드
  useEffect(() => {
    fetchWatchlist();
    fetchSectors();
    setSearchResults([]);
    setSearchQuery('');
  }, [country]);

  // 3. 종목 검색 수행
  const handleSearch = async (e) => {
    if (e) e.preventDefault();
    if (!searchQuery.trim()) return;

    setIsSearching(true);
    setSearchError('');
    try {
      const data = await apiClient.get('/api/stocks/search', {
        q: searchQuery.trim(),
        country,
      });
      setSearchResults(data);
      if (data.length === 0) {
        setSearchError('검색 결과가 없습니다.');
      }
    } catch (err) {
      console.error(err);
      setSearchError(getApiErrorMessage(err, '종목 검색에 실패했습니다.'));
    } finally {
      setIsSearching(false);
    }
  };

  // 4. 관심종목 추가
  const handleAddToWatchlist = async (stock) => {
    try {
      await apiClient.post('/api/watchlist', {
        stock_code: stock.stock_code,
        stock_name: stock.stock_name,
        country,
      });

      showAlert(`${stock.stock_name} 종목이 관심종목에 등록되었습니다.`);
      fetchWatchlist();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '관심종목 등록에 실패했습니다.'), 'error');
    }
  };

  // 5. 관심종목 삭제
  const handleRemoveFromWatchlist = async (stockCode, stockName) => {
    const confirmed = await confirm({
      title: '관심종목 삭제',
      message: `[${stockName}] 종목을 관심종목에서 삭제하시겠습니까?`,
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      await apiClient.delete(`/api/watchlist/${stockCode}`);
      showAlert(`${stockName} 종목이 삭제되었습니다.`);
      fetchWatchlist();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '관심종목 삭제에 실패했습니다.'), 'error');
    }
  };

  // 6. 커스텀 섹터 생성
  const handleCreateSector = async (e) => {
    e.preventDefault();
    if (!newSectorName.trim()) return;

    setIsCreatingSector(true);
    try {
      await apiClient.post('/api/sector/custom', {
        name: newSectorName.trim(),
        country,
      });
      showAlert('새로운 커스텀 섹터가 생성되었습니다.');
      setNewSectorName('');
      fetchSectors();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '커스텀 섹터 생성에 실패했습니다.'), 'error');
    } finally {
      setIsCreatingSector(false);
    }
  };

  // 7. 커스텀 섹터 삭제
  const handleRemoveSector = async (sectorId, sectorName) => {
    const confirmed = await confirm({
      title: '커스텀 섹터 삭제',
      message: `[${sectorName}] 섹터를 정말 삭제하시겠습니까?\n섹터 삭제 시 소속 종목들도 모두 함께 제거됩니다.`,
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      await apiClient.delete(`/api/sector/custom/${sectorId}`);
      showAlert('섹터가 정상적으로 삭제되었습니다.');
      fetchSectors();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '섹터 삭제에 실패했습니다.'), 'error');
    }
  };

  // 8. 커스텀 섹터 이름 수정 실행
  const handleUpdateSectorName = async (e) => {
    e.preventDefault();
    if (!editingSectorName.trim() || !editingSectorId) return;

    setIsUpdatingSector(true);
    try {
      await apiClient.put(`/api/sector/custom/${editingSectorId}`, {
        name: editingSectorName.trim(),
      });
      showAlert('섹터 이름이 변경되었습니다.');
      setEditingSectorId(null);
      setEditingSectorName('');
      fetchSectors();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '섹터명 수정에 실패했습니다.'), 'error');
    } finally {
      setIsUpdatingSector(false);
    }
  };

  // 9. 섹터 내 종목 추가 실행 (발행주식수 자동 수집 적용)
  const handleAddStockToSector = async (e) => {
    e.preventDefault();
    if (!selectedStockForSector || !selectedTargetSectorId) return;

    setIsAddingStockToSector(true);
    try {
      await apiClient.post(`/api/sector/custom/${selectedTargetSectorId}/stock`, {
        stock_code: selectedStockForSector.stock_code,
        stock_name: selectedStockForSector.stock_name,
        shares_outstanding: null, // 자동 수집 하도록 null 지정
      });

      showAlert(`${selectedStockForSector.stock_name} 종목이 섹터에 추가되었습니다.\n(발행주식수는 백엔드에서 자동으로 수집합니다.)`);
      setSelectedStockForSector(null);
      setSelectedTargetSectorId('');
      fetchSectors();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '섹터 종목 추가에 실패했습니다.'), 'error');
    } finally {
      setIsAddingStockToSector(false);
    }
  };

  // 10. 섹터 내 소속 종목 삭제
  const handleRemoveStockFromSector = async (sectorId, stockCode, stockName) => {
    const confirmed = await confirm({
      title: '섹터 종목 제거',
      message: `해당 섹터에서 [${stockName}] 종목을 제거하시겠습니까?`,
      confirmLabel: '제거',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      await apiClient.delete(`/api/sector/custom/${sectorId}/stock/${stockCode}`);
      showAlert(`${stockName} 종목이 섹터에서 제거되었습니다.`);
      fetchSectors();
    } catch (err) {
      showAlert(getApiErrorMessage(err, '섹터 종목 삭제에 실패했습니다.'), 'error');
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="관심종목·섹터"
        description="관심 종목을 등록하고 커스텀 섹터를 구성하여 포트폴리오 벤치마크 및 성과 비교 지표를 정의합니다."
        actions={
          <div className="inline-flex rounded-lg border border-slate-200/80 bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setCountry('KR')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                country === 'KR'
                  ? 'bg-white text-blue-700 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Globe size={14} />
              국내 주식
            </button>
            <button
              type="button"
              onClick={() => setCountry('US')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                country === 'US'
                  ? 'bg-white text-blue-700 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Globe size={14} />
              미국 주식
            </button>
          </div>
        }
      />

      {/* 1. 검색 및 검색결과 레이아웃 */}
      <section className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <Search size={17} className="text-blue-600" />
          신규 종목 검색 및 추가
        </h2>
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              placeholder={country === 'KR' ? "종목명 또는 6자리 종목코드를 입력하세요 (예: 삼성전자, 005930)" : "종목명 또는 티커를 입력하세요 (예: Apple, AAPL)"}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-10 pr-4 py-2.5 text-sm focus:outline-none focus:border-blue-500 focus:bg-white transition-colors text-slate-800"
            />
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" size={16} />
          </div>
          <button
            type="submit"
            disabled={isSearching || !searchQuery.trim()}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors shadow-xs flex items-center gap-2"
          >
            {isSearching ? <Loader2 className="animate-spin" size={16} /> : null}
            검색
          </button>
        </form>

        {country === 'US' && (
          <p className="text-xs text-slate-500 flex items-center gap-1.5 bg-slate-50 p-2.5 rounded-lg border border-slate-200/80">
            미국 주식은 실시간 야후 파이낸스(yfinance) 검색을 사용하여 다소 시간이 걸릴 수 있습니다.
          </p>
        )}

        {/* 검색 결과 리스트 */}
        <AnimatePresence>
          {searchResults.length > 0 && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="border border-slate-200/80 rounded-lg overflow-hidden bg-slate-50/50"
            >
              <div className="max-h-60 overflow-y-auto divide-y divide-slate-100">
                {searchResults.map((stock) => (
                  <div key={stock.stock_code} className="px-4 py-3 flex items-center justify-between hover:bg-white transition-colors">
                    <div className="flex items-center gap-3">
                      <span className="px-2 py-0.5 bg-slate-100 text-slate-700 font-mono tabular-nums font-semibold rounded text-xs">
                        {stock.stock_code}
                      </span>
                      <span className="font-semibold text-sm text-slate-800">{stock.stock_name}</span>
                      <span className="text-xs text-slate-400">({stock.market})</span>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleAddToWatchlist(stock)}
                        className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 border border-rose-200 text-rose-700 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1"
                      >
                        <Plus size={12} />
                        관심종목 등록
                      </button>
                      <button
                        type="button"
                        onClick={() => setSelectedStockForSector(stock)}
                        className="px-3 py-1.5 bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1"
                      >
                        <Plus size={12} />
                        섹터 추가
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {searchError && (
          <p className="text-xs font-medium text-rose-600 pl-1">{searchError}</p>
        )}
      </section>

      {/* 2. 관심종목 & 커스텀 섹터 목록 2컬럼 레이아웃 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* 왼쪽: 관심종목 관리 (col-span-5) */}
        <section className="lg:col-span-5 bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col min-h-[480px]">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <BookOpen size={17} className="text-rose-500" />
              관심종목 <span className="tabular-nums text-slate-500 font-semibold">({watchlist.length})</span>
            </h2>
          </div>

          <div className="flex-1">
            {loadingWatchlist ? (
              <div className="h-48 flex items-center justify-center">
                <Loader2 className="animate-spin text-slate-400" size={28} />
              </div>
            ) : watchlist.length === 0 ? (
              <div className="h-48 flex flex-col items-center justify-center text-slate-400 gap-1.5 border border-dashed border-slate-200 rounded-lg">
                <span className="text-xs font-semibold">등록된 관심종목이 없습니다.</span>
                <span className="text-[11px]">상단 검색창에서 종목을 찾아 등록하세요.</span>
              </div>
            ) : (
              <div
                tabIndex={0}
                role="region"
                aria-label="관심종목 목록"
                className="max-h-[480px] overflow-auto rounded-lg border border-slate-200/80"
              >
                <table className="w-full text-left border-separate border-spacing-0">
                  <thead className="sticky top-0 z-10 bg-slate-50">
                    <tr className="text-[11px] text-slate-600 font-semibold">
                      <th className="border-b border-slate-200 py-2.5 px-3">코드/티커</th>
                      <th className="border-b border-slate-200 py-2.5 px-3">종목명</th>
                      <th className="border-b border-slate-200 py-2.5 px-3 text-right">작업</th>
                    </tr>
                  </thead>
                  <tbody className="text-xs text-slate-700">
                    {watchlist.map((item) => (
                      <tr key={item.id} className="hover:bg-slate-50/80">
                        <td className="border-b border-slate-100 py-2.5 px-3">
                          <span className="font-mono tabular-nums font-semibold text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded">
                            {item.stock_code}
                          </span>
                        </td>
                        <td className="border-b border-slate-100 py-2.5 px-3 font-semibold text-slate-800">{item.stock_name}</td>
                        <td className="border-b border-slate-100 py-2.5 px-3 text-right">
                          <button
                            type="button"
                            onClick={() => handleRemoveFromWatchlist(item.stock_code, item.stock_name)}
                            className="p-1 text-slate-400 hover:text-rose-600 rounded-md hover:bg-rose-50 transition-colors"
                            title="삭제"
                          >
                            <Trash2 size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>

        {/* 오른쪽: 커스텀 섹터 관리 (col-span-7) */}
        <section className="lg:col-span-7 bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col min-h-[480px]">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <FolderPlus size={17} className="text-blue-600" />
              커스텀 섹터 <span className="tabular-nums text-slate-500 font-semibold">({sectors.length})</span>
            </h2>

            {/* 섹터 신규 생성 폼 */}
            <form onSubmit={handleCreateSector} className="flex gap-2 w-full sm:w-auto">
              <input
                type="text"
                placeholder="새 섹터명 입력"
                required
                value={newSectorName}
                onChange={(e) => setNewSectorName(e.target.value)}
                className="border border-slate-200 rounded-lg px-3 py-1.5 text-xs font-medium focus:outline-none focus:border-blue-500 w-full sm:w-40 bg-slate-50 focus:bg-white"
              />
              <button
                type="submit"
                disabled={isCreatingSector || !newSectorName.trim()}
                className="bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 text-white rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors whitespace-nowrap flex items-center gap-1"
              >
                <Plus size={12} />
                추가
              </button>
            </form>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto max-h-[540px] pr-1">
            {loadingSectors ? (
              <div className="h-48 flex items-center justify-center">
                <Loader2 className="animate-spin text-slate-400" size={28} />
              </div>
            ) : sectors.length === 0 ? (
              <div className="h-48 flex flex-col items-center justify-center text-slate-400 gap-1.5 border border-dashed border-slate-200 rounded-lg">
                <span className="text-xs font-semibold">생성된 커스텀 섹터가 없습니다.</span>
                <span className="text-[11px]">새 섹터를 생성하고 종목을 채워보세요.</span>
              </div>
            ) : (
              sectors.map((sector) => (
                <div
                  key={sector.id}
                  className="border border-slate-200/80 hover:border-slate-300 rounded-xl p-4 bg-slate-50/50 transition-colors space-y-3"
                >
                  <div className="flex items-center justify-between">
                    {editingSectorId === sector.id ? (
                      <form onSubmit={handleUpdateSectorName} className="flex items-center gap-2">
                        <input
                          type="text"
                          value={editingSectorName}
                          onChange={(e) => setEditingSectorName(e.target.value)}
                          className="border border-slate-300 bg-white rounded-lg px-2.5 py-1 text-xs font-semibold text-slate-800"
                        />
                        <button
                          type="submit"
                          disabled={isUpdatingSector}
                          className="p-1 bg-emerald-100 text-emerald-800 hover:bg-emerald-200 rounded"
                        >
                          <Check size={12} />
                        </button>
                        <button
                          type="button"
                          onClick={() => { setEditingSectorId(null); setEditingSectorName(''); }}
                          className="p-1 bg-slate-200 text-slate-700 hover:bg-slate-300 rounded"
                        >
                          <X size={12} />
                        </button>
                      </form>
                    ) : (
                      <div className="flex items-center gap-2">
                        <h3 className="font-bold text-sm text-slate-800">{sector.name}</h3>
                        <span className="text-[11px] bg-blue-50 text-blue-700 border border-blue-100 px-2 py-0.5 rounded-full font-semibold tabular-nums">
                          {sector.stocks.length} 종목
                        </span>
                      </div>
                    )}

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingSectorId(sector.id);
                          setEditingSectorName(sector.name);
                        }}
                        className="p-1.5 text-slate-400 hover:text-blue-600 rounded-md hover:bg-white transition-colors"
                        title="이름 수정"
                      >
                        <Edit3 size={13} />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRemoveSector(sector.id, sector.name)}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded-md hover:bg-white transition-colors"
                        title="섹터 삭제"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>

                  {/* 소속 종목 칩 리스트 */}
                  <div className="flex flex-wrap gap-2">
                    {sector.stocks.length === 0 ? (
                      <span className="text-[11px] text-slate-400 italic">소속된 종목이 없습니다.</span>
                    ) : (
                      sector.stocks.map((stock) => (
                        <div
                          key={stock.stock_code}
                          className="inline-flex items-center gap-1.5 pl-2.5 pr-1 py-1 bg-white border border-slate-200/80 rounded-lg text-[11px] font-semibold text-slate-700"
                        >
                          <span>{stock.stock_name}</span>
                          <span className="font-mono tabular-nums text-[10px] text-slate-400">({stock.stock_code})</span>
                          <button
                            type="button"
                            onClick={() => handleRemoveStockFromSector(sector.id, stock.stock_code, stock.stock_name)}
                            className="p-0.5 text-slate-400 hover:text-rose-600 rounded hover:bg-rose-50 transition-colors"
                            title="섹터에서 삭제"
                          >
                            <X size={11} />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* 섹터 추가 대상 선택 및 확인 모달 */}
      <NativeDialog
        isOpen={Boolean(selectedStockForSector)}
        onClose={() => { setSelectedStockForSector(null); setSelectedTargetSectorId(''); }}
        ariaLabelledBy={sectorModalTitleId}
        className="m-auto p-0 bg-white border border-slate-200/80 rounded-2xl max-w-sm w-[calc(100%-2rem)] shadow-lg backdrop:bg-slate-900/40"
      >
        {selectedStockForSector && (
          <div className="p-6 space-y-5">
            <div>
              <h3 id={sectorModalTitleId} className="text-base font-bold text-slate-900">커스텀 섹터에 종목 추가</h3>
              <p className="text-xs text-slate-500 mt-1">
                선택한 종목을 아래 커스텀 섹터로 추가합니다.
              </p>
            </div>

            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200/80 flex items-center justify-between text-xs font-semibold text-slate-700">
              <span>{selectedStockForSector.stock_name}</span>
              <span className="font-mono tabular-nums bg-slate-200/80 text-slate-600 px-2 py-0.5 rounded text-[11px]">{selectedStockForSector.stock_code}</span>
            </div>

            <form onSubmit={handleAddStockToSector} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">추가할 대상 커스텀 섹터</label>
                <select
                  required
                  value={selectedTargetSectorId}
                  onChange={(e) => setSelectedTargetSectorId(e.target.value)}
                  className="w-full border border-slate-200 rounded-lg px-3 py-2 text-xs font-medium focus:outline-none focus:border-blue-500 bg-white"
                >
                  <option value="">-- 섹터 선택 --</option>
                  {sectors.map((sec) => (
                    <option key={sec.id} value={sec.id}>{sec.name}</option>
                  ))}
                </select>
              </div>

              <p className="text-[11px] text-slate-500 leading-relaxed">
                커스텀 섹터 가중치 계산을 위한 발행주식수는 백엔드 서버에서 자동으로 수집하므로 추가 입력할 필요가 없습니다.
              </p>

              <div className="flex gap-2 pt-2 text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => { setSelectedStockForSector(null); setSelectedTargetSectorId(''); }}
                  className="flex-1 border border-slate-200 hover:bg-slate-50 rounded-lg py-2.5 text-slate-600 transition-colors"
                >
                  취소
                </button>
                <button
                  type="submit"
                  disabled={isAddingStockToSector || !selectedTargetSectorId}
                  className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 text-white rounded-lg py-2.5 transition-colors flex items-center justify-center gap-1.5"
                >
                  {isAddingStockToSector ? <Loader2 className="animate-spin" size={12} /> : null}
                  섹터에 추가
                </button>
              </div>
            </form>
          </div>
        )}
      </NativeDialog>
    </PageShell>
  );
};

export default WatchlistSectorPage;
