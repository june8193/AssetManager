import { useState, useEffect } from 'react';
import { Save, AlertCircle, Loader2 } from 'lucide-react';
import { marketService } from '../services/marketService';
import { useConfirm } from '../contexts/ConfirmContext';

/**
 * 환율 입력 및 최근 내역 조회 폼 컴포넌트입니다.
 * 
 * 일자별 USD/KRW 환율을 입력하고 서버에 저장하며, 최근 10건의 입력 내역을 테이블 형태로 표시합니다.
 * 동일 날짜에 데이터가 존재할 경우 사용자 확인 후 덮어쓰기 기능을 지원합니다.
 *
 * @returns {JSX.Element} 환율 입력 폼 및 내역 테이블
 */
export default function ExchangeRateForm() {
  const { confirm } = useConfirm();
  const today = new Date().toISOString().split('T')[0];
  const [formData, setFormData] = useState({
    date: today,
    currency: 'USD',
    rate: ''
  });
  const [rates, setRates] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  // 최근 환율 목록 가져오기
  const fetchRates = async () => {
    try {
      const data = await marketService.getExchangeRates(10);
      setRates(data);
    } catch (err) {
      console.error('환율 목록 로드 실패:', err);
    }
  };

  useEffect(() => {
    fetchRates();
  }, []);

  const handleSubmit = async (e, force = false) => {
    if (e) e.preventDefault();
    if (!formData.rate) {
      setError('환율을 입력해주세요.');
      return;
    }

    setLoading(true);
    setError('');
    setMessage('');

    const payload = {
      date: formData.date,
      currency: formData.currency,
      rate: parseFloat(formData.rate),
    };

    const applySaveSuccess = (msg) => {
      setMessage(msg);
      setFormData((prev) => ({ ...prev, rate: '' }));
      fetchRates();
    };

    try {
      await marketService.saveExchangeRate(payload, force);
      applySaveSuccess('환율이 성공적으로 저장되었습니다.');
    } catch (err) {
      if (err?.status === 409) {
        const confirmUpdate = await confirm({
          title: '환율 덮어쓰기',
          message: '해당 날짜에 이미 환율이 존재합니다. 새로운 값으로 덮어쓰시겠습니까?',
          confirmLabel: '덮어쓰기',
          destructive: true,
        });
        if (confirmUpdate) {
          try {
            await marketService.saveExchangeRate(payload, true);
            applySaveSuccess('환율이 성공적으로 업데이트되었습니다.');
          } catch (forceErr) {
            setError(forceErr.message || '업데이트 중 오류가 발생했습니다.');
          }
        }
        return;
      }
      setError(err.message || '저장 중 오류가 발생했습니다.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      {/* 입력 폼 */}
      <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
        <h3 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
          <Save size={20} className="text-blue-500" />
          환율 입력 (USD)
        </h3>
        
        <form onSubmit={(e) => handleSubmit(e)} className="grid grid-cols-1 md:grid-cols-3 gap-4 border-b border-gray-50 pb-6 mb-6">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-gray-600">날짜</label>
            <input
              type="date"
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={formData.date}
              onChange={(e) => setFormData({ ...formData, date: e.target.value })}
              required
            />
          </div>
          
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-gray-600">환율 (원/달러)</label>
            <input
              type="number"
              step="0.1"
              placeholder="예: 1380.5"
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={formData.rate}
              onChange={(e) => setFormData({ ...formData, rate: e.target.value })}
              required
            />
          </div>
          
          <div className="flex items-end">
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium py-2 px-4 rounded-lg transition-colors flex items-center justify-center gap-2 disabled:bg-blue-300"
            >
              {loading ? <Loader2 size={18} className="animate-spin" /> : <Save size={18} />}
              저장하기
            </button>
          </div>
        </form>

        {error && (
          <div className="flex items-center gap-2 text-red-600 bg-red-50 p-3 rounded-lg text-sm mb-4">
            <AlertCircle size={16} />
            {error}
          </div>
        )}
        
        {message && (
          <div className="bg-green-50 text-green-700 p-3 rounded-lg text-sm mb-4">
            {message}
          </div>
        )}
      </div>

      {/* 리스트 내역 */}
      <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200/80">
        <h3 className="text-base font-semibold text-slate-800 mb-4">최근 입력 내역</h3>
        <div
          tabIndex={0}
          role="region"
          aria-label="최근 환율 입력 내역"
          className="max-h-[420px] overflow-auto rounded-lg border border-slate-200/80"
        >
          <table className="w-full text-left border-separate border-spacing-0">
            <thead className="sticky top-0 z-10 bg-slate-50">
              <tr>
                <th className="border-b border-slate-200 py-2.5 px-3.5 text-xs font-semibold text-slate-600">날짜</th>
                <th className="border-b border-slate-200 py-2.5 px-3.5 text-xs font-semibold text-slate-600">통화</th>
                <th className="border-b border-slate-200 py-2.5 px-3.5 text-xs font-semibold text-slate-600 text-right">환율</th>
                <th className="border-b border-slate-200 py-2.5 px-3.5 text-xs font-semibold text-slate-600 text-right">입력일시</th>
              </tr>
            </thead>
            <tbody>
              {rates.length > 0 ? (
                rates.map((r, idx) => (
                  <tr key={r.id || `${r.date}-${idx}`} className="hover:bg-slate-50 transition-colors">
                    <td className="border-b border-slate-100 py-2.5 px-3.5 text-sm font-mono tabular-nums text-slate-700 font-medium">{r.date}</td>
                    <td className="border-b border-slate-100 py-2.5 px-3.5 text-sm text-slate-500">{r.currency}</td>
                    <td className="border-b border-slate-100 py-2.5 px-3.5 text-sm text-slate-900 text-right font-mono tabular-nums font-bold">
                      {r.rate.toLocaleString(undefined, { minimumFractionDigits: 1 })}
                    </td>
                    <td className="border-b border-slate-100 py-2.5 px-3.5 text-xs font-mono tabular-nums text-slate-400 text-right">
                      {r.created_at ? new Date(r.created_at.replace(' ', 'T')).toLocaleString() : '-'}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="4" className="py-8 text-center text-slate-400 text-sm italic">
                    등록된 환율 데이터가 없습니다.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
