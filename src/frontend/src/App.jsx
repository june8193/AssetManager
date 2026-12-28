import { Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { MaskingProvider } from './contexts/MaskingContext';
import { PwaUpdateProvider } from './contexts/PwaUpdateContext';
import { ToastProvider } from './contexts/ToastContext';
import { ConfirmProvider } from './contexts/ConfirmContext';
import useIsMobile from './hooks/useIsMobile';
import Sidebar from './components/Sidebar';
import SubNavTabs from './components/layout/SubNavTabs';
import { findNavItemByPath } from './constants/navigation';
import LoginPage from './components/auth/LoginPage';
import MobileLayout from './components/mobile/MobileLayout';
import MobileRouteGuard from './components/mobile/MobileRouteGuard';
import TitleManager from './components/TitleManager';
import ErrorBoundary from './components/ErrorBoundary';
import PwaUpdateBanner from './components/PwaUpdateBanner';

const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const MobileDashboardPage = lazy(() => import('./pages/mobile/MobileDashboardPage'));
const MobileAssetsPage = lazy(() => import('./pages/mobile/MobileAssetsPage'));
const MobileRatiosPage = lazy(() => import('./pages/mobile/MobileRatiosPage'));
const MobileSettingsPage = lazy(() => import('./pages/mobile/MobileSettingsPage'));
const MobileMarketPage = lazy(() => import('./pages/mobile/MobileMarketPage'));
const MobileExpensesPage = lazy(() => import('./pages/mobile/MobileExpensesPage'));
const MobileChangelogPage = lazy(() => import('./pages/mobile/MobileChangelogPage'));
const BenchmarkPage = lazy(() => import('./pages/BenchmarkPage'));
const MarketAnalysisPage = lazy(() => import('./pages/MarketAnalysisPage'));
const ExchangeRateAnalysisPage = lazy(() => import('./pages/ExchangeRateAnalysisPage'));
const StockAnalysisPage = lazy(() => import('./pages/StockAnalysisPage'));
const AssetAllocationSimulationPage = lazy(() => import('./pages/AssetAllocationSimulationPage'));
const CompoundInterestPage = lazy(() => import('./pages/CompoundInterestPage'));
const SectorPage = lazy(() => import('./pages/SectorPage'));
const ConnectionPage = lazy(() => import('./pages/ConnectionPage'));
const DbManagementPage = lazy(() => import('./pages/DbManagementPage'));
const RatioCheckPage = lazy(() => import('./pages/RatioCheckPage'));
const SnapshotWizardPage = lazy(() => import('./pages/SnapshotWizardPage'));
const WatchlistSectorPage = lazy(() => import('./pages/WatchlistSectorPage'));
const DividendAnalysisPage = lazy(() => import('./pages/DividendAnalysisPage'));
const PerformanceAnalysisPage = lazy(() => import('./pages/PerformanceAnalysisPage'));
const DbExplorerPage = lazy(() => import('./pages/DbExplorerPage'));
const SystemLogPage = lazy(() => import('./pages/SystemLogPage'));
const SystemSettingsPage = lazy(() => import('./pages/SystemSettingsPage'));
const ExpensesPage = lazy(() => import('./pages/ExpensesPage'));
const ChangelogPage = lazy(() => import('./pages/ChangelogPage'));
const PrivacyPolicyPage = lazy(() => import('./pages/PrivacyPolicyPage'));
const TermsOfServicePage = lazy(() => import('./pages/TermsOfServicePage'));

/**
 * 지연 로딩 라우트 청크를 내려받는 동안 표시하는 접근성 호환 폴백 UI
 */
function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center justify-center min-h-[240px] py-16 text-sm text-slate-500"
    >
      화면을 불러오는 중...
    </div>
  );
}

/**
 * 모바일 환경 라우트 구성
 */
function MobileAppRoutes() {
  return (
    <MobileRouteGuard>
      <MobileLayout>
        <Suspense fallback={<RouteLoadingFallback />}>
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
        </Suspense>
      </MobileLayout>
    </MobileRouteGuard>
  );
}

/**
 * 데스크톱 환경 라우트 구성
 */
function DesktopAppRoutes() {
  const { isViewer } = useAuth();
  const location = useLocation();
  const activeNavItem = findNavItemByPath(location.pathname);
  const showSubNavTabs =
    Boolean(activeNavItem?.tabs?.length > 1) && !(isViewer && activeNavItem.adminOnly);

  return (
    <div className="flex h-dvh bg-slate-50 text-slate-900 font-sans overflow-hidden">
      <a
        href="#main-content"
        className="visually-hidden fixed left-4 top-4 z-[100] rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900"
      >
        본문 바로가기
      </a>
      <Sidebar />
      <main
        id="main-content"
        tabIndex={-1}
        className="flex-1 min-w-0 overflow-y-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600"
      >
        {showSubNavTabs && (
          <div className="border-b border-slate-200/80 bg-white">
            <SubNavTabs
              items={activeNavItem.tabs}
              ariaLabel={`${activeNavItem.label} 하위 메뉴`}
              className="mx-auto w-full max-w-7xl border-b-0 px-6 md:px-8"
            />
          </div>
        )}
        <Suspense fallback={<RouteLoadingFallback />}>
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
        </Suspense>
      </main>
    </div>
  );
}

function AppGate() {
  const isMobile = useIsMobile();
  const { status } = useAuth();

  if (status === 'loading') {
    return (
      <div className="min-h-dvh flex items-center justify-center bg-slate-50 text-slate-500 text-sm">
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
          <ToastProvider>
            <ConfirmProvider>
              <TitleManager />
              <PwaUpdateBanner />
              <AuthProvider>
                <Suspense fallback={<RouteLoadingFallback />}>
                  <Routes>
                    <Route path="/privacy" element={<PrivacyPolicyPage />} />
                    <Route path="/terms" element={<TermsOfServicePage />} />
                    <Route path="*" element={<AppGate />} />
                  </Routes>
                </Suspense>
              </AuthProvider>
            </ConfirmProvider>
          </ToastProvider>
        </PwaUpdateProvider>
      </Router>
    </ErrorBoundary>
  );
}

export default App;
