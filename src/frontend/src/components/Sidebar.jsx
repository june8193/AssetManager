import React, { useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Activity,
  Calculator,
  ChevronLeft,
  ChevronsUpDown,
  Database,
  Eye,
  EyeOff,
  HelpCircle,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PieChart,
  Receipt,
  Server,
  ShieldCheck,
  TrendingUp,
  User,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useMasking } from '../contexts/MaskingContext';
import { DESKTOP_NAV_SECTIONS, isNavItemActive } from '../constants/navigation';
import { LEGAL_DOCUMENTS } from './legal/LegalLinks';

const SIDEBAR_STORAGE_KEY = 'assetmanager.sidebar.collapsed';

const NAV_ICONS = {
  dashboard: LayoutDashboard,
  expenses: Receipt,
  'portfolio-analysis': PieChart,
  simulation: Calculator,
  'market-analysis': TrendingUp,
  'data-management': Database,
  system: Server,
};

function readInitialCollapsed() {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
}

function writeCollapsed(collapsed) {
  try {
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed));
  } catch {
    // 저장소가 비활성화된 환경(시크릿 모드 등)에서는 메모리 상태만 유지
  }
}

function RoleBadge({ role, isViewer }) {
  if (!role) return null;
  const colorClass = isViewer ? 'bg-amber-100 text-amber-700' : 'bg-blue-100 text-blue-700';
  return (
    <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${colorClass}`}>
      {role}
    </span>
  );
}

/**
 * 슬림 좌측 사이드바 (A안: 4섹션 · 7메뉴, Viewer 5메뉴, 아코디언 제거)
 */
const Sidebar = () => {
  const [isCollapsed, setIsCollapsed] = useState(readInitialCollapsed);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const profilePopoverId = useId();
  const profileContainerRef = useRef(null);
  const profileTriggerRef = useRef(null);

  const location = useLocation();
  const { isMasked, toggleMasking } = useMasking();
  const { user, isViewer, devRoleSwitcherEnabled, switchDevRole, logout } = useAuth();

  const isOpen = !isCollapsed;
  const appVersion = import.meta.env.VITE_APP_VERSION || '0.0.0';
  const visibleSections = DESKTOP_NAV_SECTIONS.filter(
    (section) => !(isViewer && section.adminOnly)
  );
  const userInitial = user?.email ? user.email.trim().charAt(0).toUpperCase() : null;

  useEffect(() => {
    if (!isProfileOpen) return undefined;

    const handlePointerDown = (event) => {
      if (!profileContainerRef.current?.contains(event.target)) {
        setIsProfileOpen(false);
      }
    };

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setIsProfileOpen(false);
        profileTriggerRef.current?.focus();
      }
    };

    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isProfileOpen]);

  const toggleSidebar = () => {
    setIsCollapsed((prev) => {
      const next = !prev;
      writeCollapsed(next);
      return next;
    });
  };

  const closeProfile = () => setIsProfileOpen(false);

  const handleDevRoleSwitch = async () => {
    closeProfile();
    await switchDevRole(isViewer ? 'admin' : 'viewer');
  };

  const handleLogout = async () => {
    closeProfile();
    await logout();
  };

  return (
    <aside
      aria-label="사이드바"
      className={`relative z-50 flex shrink-0 flex-col border-r border-slate-200/80 bg-white transition-all duration-200 ${
        isOpen ? 'w-60' : 'w-16'
      }`}
    >
      {/* 사이드바 접기/펼치기 토글 */}
      <button
        type="button"
        onClick={toggleSidebar}
        className="absolute -right-3 top-4 z-50 flex h-6 w-6 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500 shadow-xs transition-colors hover:border-slate-300 hover:text-blue-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
        aria-label={isOpen ? '사이드바 접기' : '사이드바 펼치기'}
        title={isOpen ? '사이드바 접기' : '사이드바 펼치기'}
      >
        {isOpen ? <ChevronLeft size={14} /> : <Menu size={14} />}
      </button>

      {/* 로고 및 버전 배지 */}
      <div
        className={`flex h-14 shrink-0 items-center border-b border-slate-200/80 overflow-hidden ${
          isOpen ? 'gap-2 px-4' : 'justify-center px-2'
        }`}
      >
        <Link
          to="/"
          aria-label="AssetManager"
          title={!isOpen ? 'AssetManager' : undefined}
          className="flex min-w-0 items-center gap-2 whitespace-nowrap rounded-md transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
        >
          <Activity className="shrink-0 text-blue-600" size={22} />
          {isOpen && (
            <span className="font-headline text-lg font-bold tracking-tight text-slate-900">
              AssetManager
            </span>
          )}
        </Link>
        {isOpen && (
          <Link
            to="/changelog"
            aria-label={`업데이트 내역 (v${appVersion})`}
            title="업데이트 내역"
            className="shrink-0 rounded-md border border-slate-200/80 bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-500 transition-colors hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
          >
            v{appVersion}
          </Link>
        )}
      </div>

      {/* 메인 네비게이션 (4섹션 · 7메뉴, 아코디언 없음) */}
      <nav
        aria-label="메인 메뉴"
        className={`flex flex-1 flex-col gap-4 overflow-y-auto py-3 ${isOpen ? 'px-3' : 'px-2'}`}
      >
        {visibleSections.map((section, sectionIndex) => (
          <div key={section.id} className="flex flex-col gap-0.5">
            {isOpen ? (
              <div
                data-sidebar-section-label=""
                className="px-2.5 pb-1 text-[11px] font-semibold tracking-wide text-slate-400"
              >
                {section.label}
              </div>
            ) : (
              sectionIndex > 0 && (
                <div aria-hidden="true" className="mx-2 my-1 border-t border-slate-100" />
              )
            )}

            {section.items.map((item) => {
              const Icon = NAV_ICONS[item.id] || LayoutDashboard;
              const active = isNavItemActive(item, location.pathname);

              return (
                <Link
                  key={item.id}
                  to={item.path}
                  aria-current={active ? 'page' : undefined}
                  title={!isOpen ? item.label : undefined}
                  className={`flex items-center gap-2.5 rounded-lg py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 ${
                    isOpen ? 'px-2.5' : 'justify-center px-0'
                  } ${
                    active
                      ? 'bg-blue-50 text-blue-700'
                      : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                  }`}
                >
                  <Icon size={18} className="shrink-0" />
                  {isOpen && <span className="truncate whitespace-nowrap">{item.label}</span>}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      {/* 하단 액션 영역: 사용법 안내 + 모자이크 1클릭 토글 + 1줄 프로필 팝오버 */}
      <div
        className={`flex shrink-0 flex-col gap-1.5 border-t border-slate-200/80 ${
          isOpen ? 'p-3' : 'p-2'
        }`}
      >
        <a
          href="/guide"
          aria-label={!isOpen ? '사용법 안내' : undefined}
          title={!isOpen ? '사용법 안내' : undefined}
          className={`flex items-center gap-2.5 rounded-lg py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 ${
            isOpen ? 'px-2.5' : 'justify-center px-0'
          }`}
        >
          <HelpCircle size={18} className="shrink-0" aria-hidden="true" />
          {isOpen && <span className="truncate whitespace-nowrap">사용법 안내</span>}
        </a>

        <button
          type="button"
          onClick={toggleMasking}
          aria-pressed={isMasked}
          aria-label="모자이크 모드"
          title={!isOpen ? '모자이크 모드' : undefined}
          className={`flex items-center rounded-lg py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 ${
            isOpen ? 'justify-between gap-2.5 px-2.5' : 'justify-center px-0'
          } ${
            isMasked
              ? 'bg-amber-50 text-amber-700'
              : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
          }`}
        >
          <span className="flex min-w-0 items-center gap-2.5">
            {isMasked ? <EyeOff size={18} className="shrink-0" /> : <Eye size={18} className="shrink-0" />}
            {isOpen && <span className="truncate whitespace-nowrap">모자이크 모드</span>}
          </span>
          {isOpen && (
            <span
              className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                isMasked ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-500'
              }`}
            >
              {isMasked ? 'ON' : 'OFF'}
            </span>
          )}
        </button>

        {/* 1줄 프로필 팝오버 */}
        <div ref={profileContainerRef} className="relative">
          <button
            ref={profileTriggerRef}
            type="button"
            onClick={() => setIsProfileOpen((prev) => !prev)}
            aria-label="프로필 메뉴"
            aria-expanded={isProfileOpen}
            aria-controls={isProfileOpen ? profilePopoverId : undefined}
            title={!isOpen ? user?.email || '프로필 메뉴' : undefined}
            className={`flex w-full items-center rounded-lg py-1.5 text-left text-sm transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 ${
              isOpen ? 'gap-2 px-2' : 'justify-center px-0'
            } ${
              isProfileOpen
                ? 'bg-slate-100 text-slate-900'
                : 'text-slate-700 hover:bg-slate-50'
            }`}
          >
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600 ring-1 ring-slate-200/80">
              {userInitial || <User size={15} />}
            </span>
            {isOpen && (
              <>
                <span className="min-w-0 flex-1 truncate text-xs font-medium text-slate-700">
                  {user?.email || '계정'}
                </span>
                <RoleBadge role={user?.role} isViewer={isViewer} />
                <ChevronsUpDown size={14} className="shrink-0 text-slate-400" />
              </>
            )}
          </button>

          {isProfileOpen && (
            <div
              id={profilePopoverId}
              role="region"
              aria-label="프로필 메뉴"
              className={`absolute z-50 w-56 rounded-xl border border-slate-200/80 bg-white p-1.5 shadow-sm ${
                isOpen ? 'bottom-full left-0 mb-2' : 'bottom-0 left-full ml-2'
              }`}
            >
              {(user?.email || user?.role) && (
                <div className="mb-1 border-b border-slate-100 px-2.5 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-medium text-slate-800" title={user?.email}>
                      {user?.email || '계정'}
                    </span>
                    <RoleBadge role={user?.role} isViewer={isViewer} />
                  </div>
                </div>
              )}

              {devRoleSwitcherEnabled && (
                <button
                  type="button"
                  onClick={handleDevRoleSwitch}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600"
                >
                  <ShieldCheck size={15} className="shrink-0 text-slate-500" />
                  <span>{isViewer ? 'Admin으로 전환' : 'Viewer로 전환'}</span>
                </button>
              )}

              <Link
                to="/changelog"
                onClick={closeProfile}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600"
              >
                <History size={15} className="shrink-0 text-slate-500" />
                <span>업데이트 내역</span>
              </Link>

              {LEGAL_DOCUMENTS.map((doc) => (
                <Link
                  key={doc.path}
                  to={doc.path}
                  onClick={closeProfile}
                  className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600"
                >
                  <span>{doc.label}</span>
                </Link>
              ))}

              <div aria-hidden="true" className="my-1 border-t border-slate-100" />

              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-rose-50 hover:text-rose-600 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-rose-600"
              >
                <LogOut size={15} className="shrink-0" />
                <span>로그아웃</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
};

export default Sidebar;
