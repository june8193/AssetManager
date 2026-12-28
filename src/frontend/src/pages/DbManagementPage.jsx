import React, { useState } from 'react';
import AccountsTab from '../components/db/AccountsTab';
import AssetsTab from '../components/db/AssetsTab';
import TransactionsTab from '../components/db/TransactionsTab';
import SnapshotsTab from '../components/db/SnapshotsTab';
import ExchangeRatesTab from '../components/db/ExchangeRatesTab';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';
import { Wallet, BarChart3, Receipt, Camera, Coins } from 'lucide-react';

/**
 * 마스터 관리(계좌·자산·거래내역·스냅샷·환율 원천 데이터) 통합 페이지 컴포넌트입니다.
 */
const DbManagementPage = () => {
  const [activeTab, setActiveTab] = useState('accounts');

  const tabs = [
    { id: 'accounts', label: '계좌 관리', icon: <Wallet size={16} /> },
    { id: 'assets', label: '자산 마스터', icon: <BarChart3 size={16} /> },
    { id: 'transactions', label: '거래 내역', icon: <Receipt size={16} /> },
    { id: 'snapshots', label: '스냅샷', icon: <Camera size={16} /> },
    { id: 'exchange-rates', label: '환율 관리', icon: <Coins size={16} /> },
  ];

  return (
    <PageShell maxWidth="full">
      <PageHeader
        title="마스터 관리"
        description="시스템의 원천 데이터를 조회하고 직접 수정할 수 있습니다."
      />

      {/* 탭 메뉴 */}
      <div className="flex overflow-x-auto border-b border-slate-200/80">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${
              activeTab === tab.id
                ? 'border-blue-600 text-blue-700'
                : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900'
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </div>

      {/* 탭별 콘텐츠 영역 */}
      <div className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-sm">
        {activeTab === 'accounts' && <AccountsTab />}
        {activeTab === 'assets' && <AssetsTab />}
        {activeTab === 'transactions' && <TransactionsTab />}
        {activeTab === 'snapshots' && <SnapshotsTab />}
        {activeTab === 'exchange-rates' && <ExchangeRatesTab />}
      </div>
    </PageShell>
  );
};

export default DbManagementPage;
