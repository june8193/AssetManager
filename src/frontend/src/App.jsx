import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { MaskingProvider } from './contexts/MaskingContext';
import { PwaUpdateProvider } from './contexts/PwaUpdateContext';
import useIsMobile from './hooks/useIsMobile';
import Sidebar from './components/Sidebar';
import LoginPage from './components/auth/LoginPage';
import MobileLayout from './components/mobile/MobileLayout';
import MobileRouteGuard from './components/mobile/MobileRouteGuard';
import DashboardPage from './pages/DashboardPage';
import MobileDashboardPage from './pages/mobile/MobileDashboardPage';
import MobileAssetsPage from './pages/mobile/MobileAssetsPage';
import MobileRatiosPage from './pages/mobile/MobileRatiosPage';
import MobileSettingsPage from './pages/mobile/MobileSettingsPage';
import MobileMarketPage from './pages/mobile/MobileMarketPage';
import MobileExpensesPage from './pages/mobile/MobileExpensesPage';
import MobileChangelogPage from './pages/mobile/MobileChangelogPage';
import BenchmarkPage from './pages/BenchmarkPage';
import MarketAnalysisPage from './pages/MarketAnalysisPage';
import ExchangeRateAnalysisPage from './pages/ExchangeRateAnalysisPage';
import StockAnalysisPage from './pages/StockAnalysisPage';
import AssetAllocationSimulationPage from './pages/AssetAllocationSimulationPage';
import CompoundInterestPage from './pages/CompoundInterestPage';
import SectorPage from './pages/SectorPage';
import ConnectionPage from './pages/ConnectionPage';
import DbManagementPage from './pages/DbManagementPage';
import RatioCheckPage from './pages/RatioCheckPage';
import SnapshotWizardPage from './pages/SnapshotWizardPage';
import WatchlistSectorPage from './pages/WatchlistSectorPage';
import DividendAnalysisPage from './pages/DividendAnalysisPage';
import PerformanceAnalysisPage from './pages/PerformanceAnalysisPage';
import DbExplorerPage from './pages/DbExplorerPage';
import SystemLogPage from './pages/SystemLogPage';
import SystemSettingsPage from './pages/SystemSettingsPage';
import ExpensesPage from './pages/ExpensesPage';
import ChangelogPage from './pages/ChangelogPage';
import PrivacyPolicyPage from './pages/PrivacyPolicyPage';
import TermsOfServicePage from './pages/TermsOfServicePage';
import TitleManager from './components/TitleManager';
import ErrorBoundary from './components/ErrorBoundary';
import PwaUpdateBanner from './components/PwaUpdateBanner';

/**
 * 모바일 환경 라우트 구성
 */
function MobileAppRoutes() {
  return (
    <MobileRouteGuard>
      <MobileLayout>
        <Routes>
          <Route path="/" element={<MobileDashboardPage />} />
          <Route path="/dashboard" element={<MobileDashboardPage />} />
          <Route path="/m/dashboard" element={<MobileDashboardPage />} />
          <Route path="/m/assets" element={<MobileAssetsPage />} />
          <Route path="/m/expenses" element={<MobileExpensesPage />} />
          <Route path="/m/market" element={<MobileMarketPage />} />
          <Route path="/m/ratios" element={<MobileRatiosPage />} />
          <Route path="/m/settings" element={<MobileSettingsPage />} />
          <Route path="/m/changelog" element={<MobileChangelogPage />} />
          {/* 비허용 데스크톱 경로는 MobileRouteGuard에서 자동으로 / 로 리다이렉트됨 */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </MobileLayout>
    </MobileRouteGuard>
  );
}

/**
 * 데스크톱 환경 라우트 구성
 */
function DesktopAppRoutes() {
  const { isViewer } = useAuth();

  return (
    <div className="flex h-screen bg-slate-50 text-slate-900 font-sans overflow-hidden">
      <Sidebar />
      <div className="flex-1 min-w-0 overflow-y-auto">
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/benchmark" element={<BenchmarkPage />} />
          <Route path="/benchmark/compare-returns" element={<SectorPage />} />
          <Route path="/market/analysis" element={<MarketAnalysisPage />} />
          <Route path="/market/exchange-rate" element={<ExchangeRateAnalysisPage />} />
          <Route path="/market/stock-analysis" element={<StockAnalysisPage />} />
          <Route path="/ratios/check" element={<RatioCheckPage />} />
          <Route path="/dividend" element={<DividendAnalysisPage />} />
          <Route path="/performance" element={<PerformanceAnalysisPage />} />
          <Route path="/simulation/asset-allocation" element={<AssetAllocationSimulationPage />} />
          <Route path="/simulation/compound-interest" element={<CompoundInterestPage />} />
          <Route path="/expenses" element={<ExpensesPage />} />
          <Route path="/changelog" element={<ChangelogPage />} />
          <Route path="/connection" element={isViewer ? <Navigate to="/" replace /> : <ConnectionPage />} />
          <Route path="/db" element={isViewer ? <Navigate to="/" replace /> : <DbManagementPage />} />
          <Route path="/db/snapshots/new" element={isViewer ? <Navigate to="/" replace /> : <SnapshotWizardPage />} />
          <Route path="/db/watchlist-sector" element={isViewer ? <Navigate to="/" replace /> : <WatchlistSectorPage />} />
          <Route path="/system/db-explorer" element={isViewer ? <Navigate to="/" replace /> : <DbExplorerPage />} />
          <Route path="/system/logs" element={isViewer ? <Navigate to="/" replace /> : <SystemLogPage />} />
          <Route path="/system/settings" element={isViewer ? <Navigate to="/" replace /> : <SystemSettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  );
}

function AppGate() {
  const isMobile = useIsMobile();
  const { status } = useAuth();

  if (status === 'loading') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 text-sm">
        인증 상태 확인 중...
      </div>
    );
  }

  if (status !== 'authenticated') {
    return <LoginPage />;
  }

  return (
    <MaskingProvider>
      {isMobile ? <MobileAppRoutes /> : <DesktopAppRoutes />}
    </MaskingProvider>
  );
}

function App() {
  return (
    <ErrorBoundary>
      <Router>
        <PwaUpdateProvider>
          <TitleManager />
          <PwaUpdateBanner />
          <AuthProvider>
            <Routes>
              <Route path="/privacy" element={<PrivacyPolicyPage />} />
              <Route path="/terms" element={<TermsOfServicePage />} />
              <Route path="*" element={<AppGate />} />
            </Routes>
          </AuthProvider>
        </PwaUpdateProvider>
      </Router>
    </ErrorBoundary>
  );
}

export default App;
