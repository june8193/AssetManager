import React, { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Camera, ChevronLeft, ChevronRight, RefreshCw, Save } from 'lucide-react';
import { useSnapshotWizardEngine } from '../hooks/useSnapshotWizardEngine';
import { useToast } from '../contexts/ToastContext';
import { useConfirm } from '../contexts/ConfirmContext';
import {
  WizardProgressBar,
  Step1BasicInfo,
  Step2BankDetail,
  Step3BrokerageSelect,
  Step4BrokerageDetail,
  Step5FinalConfirm,
} from '../components/snapshot/wizard';

/**
 * 신규 스냅샷 생성을 위한 통합 위저드 페이지 컴포넌트입니다.
 * 5단계의 과정을 통해 은행(현금)과 증권(주식)의 자산 상태를 한 번에 기록합니다.
 * 순서: 1단계(기본정보/은행선택) -> 2단계(은행상세) -> 3단계(증권선택) -> 4단계(증권상세) -> 5단계(최종확인)
 */
const SnapshotWizardPage = () => {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { confirm } = useConfirm();
  const engine = useSnapshotWizardEngine();
  const stepContentRef = useRef(null);
  const prevStepRef = useRef(engine.step);

  // 단계 전환 시 새 단계의 제목(WizardStepHeading)으로 포커스를 이동하여 키보드·보조기기 탐색을 돕는다
  useEffect(() => {
    if (prevStepRef.current !== engine.step) {
      prevStepRef.current = engine.step;
      const heading = stepContentRef.current?.querySelector('[data-wizard-step-heading]');
      heading?.focus();
    }
  }, [engine.step]);

  const handleCancel = async () => {
    const confirmed = await confirm({
      title: '스냅샷 생성 취소',
      message: '스냅샷 생성을 취소하시겠습니까? 입력 중인 데이터는 저장되지 않습니다.',
      confirmLabel: '취소하고 나가기',
      destructive: true,
    });
    if (confirmed) {
      navigate('/db');
    }
  };

  const withToast = (fn) => async (...args) => {
    const res = await fn(...args);
    if (res && res.ok === false && res.message) {
      toast.error(res.message);
    }
    return res;
  };

  const handleNext = async () => {
    const res = engine.goToNext();
    if (res && res.ok === false) {
      if (res.needsConfirmation) {
        const confirmed = await confirm({
          title: '단계 건너뛰기',
          message: res.message,
          confirmLabel: '건너뛰기',
        });
        if (confirmed) {
          engine.goToNext({ confirmed: true });
        }
      } else if (res.message) {
        toast.warning(res.message);
      }
    }
  };

  const handleSave = async () => {
    const res = await engine.handleFinalSave();
    if (res?.ok) {
      toast.success('스냅샷이 성공적으로 저장되었습니다.');
      navigate('/db');
    } else if (res?.message) {
      toast.error(res.message);
    }
  };

  const isSaveDisabled = !engine.canSave;
  const containerWidthClass = engine.step === 4 ? 'max-w-6xl' : 'max-w-4xl';

  return (
    <div className={`${containerWidthClass} mx-auto px-4 py-8`} data-testid="snapshot-wizard-page">
      {/* 페이지 헤더 */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-blue-100 text-blue-600 rounded-lg">
            <Camera size={24} />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">신규 스냅샷 생성</h1>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <p className="text-slate-500 text-sm">현재 자산 상태를 기록하기 위한 통합 위저드를 시작합니다.</p>
              {engine.latestSnapshotDate && (
                <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full border border-blue-100 font-bold">
                  최근 스냅샷: {engine.latestSnapshotDate}
                </span>
              )}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={handleCancel}
          className="px-4 py-2 text-sm text-slate-500 hover:text-slate-700 transition-colors"
        >
          취소
        </button>
      </div>

      {/* 스텝 인디케이터 */}
      <WizardProgressBar step={engine.step} totalSteps={engine.totalSteps} />

      {/* 콘텐츠 영역 */}
      <div
        ref={stepContentRef}
        className="bg-white rounded-xl shadow-sm border border-slate-200 p-8 min-h-[400px]"
      >
        {engine.step === 1 && (
          <Step1BasicInfo
            inputDate={engine.inputDate}
            setInputDate={engine.setInputDate}
            exchangeRate={engine.exchangeRate}
            bankAccounts={engine.bankAccounts}
            selectedAccountIds={engine.selectedAccountIds}
            loadingAccounts={engine.loadingAccounts}
            toggleAccountSelection={engine.toggleAccountSelection}
            selectAllBank={engine.selectAllBank}
          />
        )}
        {engine.step === 2 && (
          <Step2BankDetail
            currentAccIdx={engine.currentAccIdx}
            selectedBankIds={engine.selectedBankIds}
            accounts={engine.accounts}
            accountsFormData={engine.accountsFormData}
            inputDate={engine.inputDate}
            processing={engine.processing}
            existingTxs={engine.existingTxs}
            loadingExistingTxs={engine.loadingExistingTxs}
            updateAccData={engine.updateAccData}
            addTx={engine.addTx}
            removeTx={engine.removeTx}
            updateTx={engine.updateTx}
            calculateBankDiff={withToast(engine.calculateBankDiff)}
            handleConfirmAccount={withToast(engine.handleConfirmAccount)}
          />
        )}
        {engine.step === 3 && (
          <Step3BrokerageSelect
            brokerageAccounts={engine.brokerageAccounts}
            selectedAccountIds={engine.selectedAccountIds}
            loadingAccounts={engine.loadingAccounts}
            toggleAccountSelection={engine.toggleAccountSelection}
            selectAllBrokerage={engine.selectAllBrokerage}
          />
        )}
        {engine.step === 4 && (
          <Step4BrokerageDetail
            currentAccIdx={engine.currentAccIdx}
            selectedBrokerageIds={engine.selectedBrokerageIds}
            accounts={engine.accounts}
            assets={engine.assets}
            accountsFormData={engine.accountsFormData}
            inputDate={engine.inputDate}
            exchangeRate={engine.exchangeRate}
            processing={engine.processing}
            existingTxs={engine.existingTxs}
            loadingExistingTxs={engine.loadingExistingTxs}
            updateAccData={engine.updateAccData}
            addTx={engine.addTx}
            removeTx={engine.removeTx}
            updateTx={engine.updateTx}
            calculateAccountDiff={withToast(engine.calculateAccountDiff)}
            handleConfirmAccount={withToast(engine.handleConfirmAccount)}
          />
        )}
        {engine.step === 5 && (
          <Step5FinalConfirm
            accounts={engine.accounts}
            selectedAccountIds={engine.selectedAccountIds}
            accountsFormData={engine.accountsFormData}
            step5Warnings={engine.step5Warnings}
            warningConfirmed={engine.step5WarningConfirmed}
            onWarningConfirmChange={engine.setStep5WarningConfirmed}
          />
        )}
      </div>

      {/* 네비게이션 버튼 */}
      <div className="flex justify-between mt-8">
        <button
          type="button"
          onClick={engine.goToPrev}
          disabled={engine.step === 1}
          className={`flex items-center gap-2 px-6 py-2 rounded-lg font-medium transition-colors ${
            engine.step === 1
              ? 'bg-slate-100 text-slate-400 cursor-not-allowed'
              : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
          }`}
        >
          <ChevronLeft size={18} /> 이전
        </button>

        {engine.step < 5 ? (
          <button
            type="button"
            onClick={handleNext}
            disabled={engine.processing}
            className="flex items-center gap-2 px-6 py-2 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700 transition-colors shadow-sm disabled:opacity-50"
          >
            다음 <ChevronRight size={18} />
          </button>
        ) : (
          <button
            type="button"
            onClick={handleSave}
            disabled={isSaveDisabled}
            className={`flex items-center gap-2 px-6 py-2 rounded-lg font-medium transition-colors shadow-sm ${
              isSaveDisabled
                ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                : 'bg-emerald-600 text-white hover:bg-emerald-700'
            }`}
          >
            {engine.processing ? (
              <>
                <RefreshCw size={18} className="animate-spin" /> 저장 중...
              </>
            ) : (
              <>
                <Save size={18} /> 저장하기
              </>
            )}
          </button>
        )}
      </div>
    </div>
  );
};

export default SnapshotWizardPage;
