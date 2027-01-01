import React, { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight, Eye, EyeOff, Link2, LogOut, RefreshCw, ShieldCheck, Unlink } from 'lucide-react';
import LegalLinks from '../../components/legal/LegalLinks';
import { useAuth } from '../../contexts/AuthContext';
import { useMasking } from '../../contexts/MaskingContext';
import { usePwaUpdate } from '../../contexts/PwaUpdateContext';
import { apiClient } from '../../services/apiClient';
import { oauthService } from '../../services/oauthService';
import { systemService } from '../../services/systemService';
import { formatDateTime } from '../../utils/formatters';

const UPDATE_STATUS_META = {
  checking: { className: 'text-[#3182F6]', label: () => '확인 중...' },
  'up-to-date': { className: 'text-[#00A870]', label: () => '최신 버전입니다' },
  'update-available': {
    className: 'text-[#3182F6]',
    label: (availableVersion) =>
      availableVersion?.version
        ? `새 버전이 있습니다 (v${availableVersion.version})`
        : '새 버전이 있습니다',
  },
  applying: { className: 'text-[#3182F6]', label: () => '업데이트 적용 중...' },
  error: { className: 'text-[#F04452]', label: () => '업데이트 확인 실패' },
};

/**
 * 모바일 환경 설정 페이지 (`/m/settings`, 클린 라이트 톤)
 * 1. 개인정보 보호: 자산 금액 마스킹 스위치 On/Off
 * 2. 백엔드 서버 헬스체크: Ping 상태, 응답 시간(Latency), 실시간 재확인
 * 3. 앱 정보 및 읽기 전용 모드 안내
 */
export default function MobileSettingsPage() {
  const { isMasked, toggleMasking } = useMasking();
  const { user, isViewer, devRoleSwitcherEnabled, switchDevRole, logout } = useAuth();
  const {
    currentBuildInfo,
    status: updateStatus,
    availableVersion,
    checkForUpdate,
    applyUpdate,
  } = usePwaUpdate();
  const updateStatusMeta = UPDATE_STATUS_META[updateStatus] || null;

  const [healthStatus, setHealthStatus] = useState('checking'); // 'online' | 'offline' | 'checking'
  const [latency, setLatency] = useState(null);
  const [lastChecked, setLastChecked] = useState(null);
  const [isChecking, setIsChecking] = useState(false);

  const [oauthConnections, setOauthConnections] = useState([]);
  const [oauthLoading, setOauthLoading] = useState(true);
  const [oauthError, setOauthError] = useState(null);
  const [revokingId, setRevokingId] = useState(null);

  const loadOAuthConnections = useCallback(async () => {
    setOauthLoading(true);
    setOauthError(null);
    try {
      const items = await oauthService.getMyConnections();
      setOauthConnections(Array.isArray(items) ? items : []);
    } catch (err) {
      setOauthError(err?.data?.detail || err?.message || 'OAuth 연결 목록을 불러오지 못했습니다.');
    } finally {
      setOauthLoading(false);
    }
  }, []);

  const handleRevokeOAuthConnection = async (conn) => {
    const confirmed = window.confirm(`'${conn.client_name}' 앱과의 연결을 해제하시겠습니까?`);
    if (!confirmed) return;

    try {
      setRevokingId(conn.id);
      setOauthError(null);
      await oauthService.revokeMyConnection(conn.id);
      await loadOAuthConnections();
    } catch (err) {
      setOauthError(err?.data?.detail || err?.message || 'OAuth 연결 해제 중 오류가 발생했습니다.');
    } finally {
      setRevokingId(null);
    }
  };

  const checkServerHealth = useCallback(async () => {
    setIsChecking(true);
    const startTime = performance.now();

    try {
      if (isViewer) {
        await apiClient.get('/api/health');
      } else {
        await systemService.getTaskStatus();
      }
      const endTime = performance.now();
      const durationMs = Math.round(endTime - startTime);

      setLatency(durationMs);
      setHealthStatus('online');
      setLastChecked(new Date());
    } catch {
      setHealthStatus('offline');
      setLatency(null);
      setLastChecked(new Date());
    } finally {
      setIsChecking(false);
    }
  }, [isViewer]);

  useEffect(() => {
    checkServerHealth();
    loadOAuthConnections();
  }, [checkServerHealth, loadOAuthConnections]);

  const formatLastCheckedTime = (date) => {
    if (!date) return '-';
    return date.toLocaleTimeString('ko-KR', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  return (
    <div className="space-y-3 max-w-md mx-auto pb-6">
      {/* 1. 개인정보 보호 (마스킹 토글) */}
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3">
        <h2 className="text-[15px] font-bold text-[#191F28]">개인정보 보호</h2>

        <div className="flex items-center justify-between py-2">
          <div className="flex items-center gap-3">
            <div
              className={`w-9 h-9 rounded-full flex items-center justify-center transition-colors ${
                isMasked ? 'bg-[#E8F3FF] text-[#3182F6]' : 'bg-[#F2F4F6] text-[#6B7684]'
              }`}
            >
              {isMasked ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </div>
            <div>
              <span className="text-[13px] font-semibold text-[#191F28] block">
                자산 금액 마스킹
              </span>
              <span className="text-xs text-[#8B95A1]">
                {isMasked ? '금액이 ***로 숨겨짐' : '모든 금액 정상 표시'}
              </span>
            </div>
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={isMasked}
            aria-label="자산 금액 마스킹"
            onClick={toggleMasking}
            className={`relative inline-flex h-7 w-12 items-center rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-[#3182F6]/30 ${
              isMasked ? 'bg-[#3182F6]' : 'bg-[#CBD5E1]'
            }`}
          >
            <span
              className={`inline-block h-5 w-5 transform rounded-full bg-white shadow-xs transition-transform ${
                isMasked ? 'translate-x-6' : 'translate-x-1'
              }`}
            />
          </button>
        </div>

        <p className="text-xs text-[#8B95A1] leading-relaxed pt-2 border-t border-[#F2F4F6]">
          화면의 모든 자산 총액 및 개별 잔고를 마스킹하여 외부 시선으로부터 소중한 자산 정보를 보호합니다.
        </p>
      </section>

      {/* 2. 서버 연결 상태 (헬스체크 카드) */}
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-[15px] font-bold text-[#191F28]">서버 연결 상태</h2>

          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold ${
              healthStatus === 'online'
                ? 'bg-[#E8F8F2] text-[#00A870]'
                : healthStatus === 'offline'
                ? 'bg-[#FFF0F1] text-[#F04452]'
                : 'bg-[#FFF8E6] text-[#D97706]'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                healthStatus === 'online'
                  ? 'bg-[#00A870]'
                  : healthStatus === 'offline'
                  ? 'bg-[#F04452]'
                  : 'bg-[#D97706] animate-ping'
              }`}
            />
            <span>
              {healthStatus === 'online'
                ? '정상 연결됨 (Online)'
                : healthStatus === 'offline'
                ? '연결 실패 (Offline)'
                : '확인 중...'}
            </span>
          </div>
        </div>

        <div className="divide-y divide-[#F2F4F6] text-xs tabular-nums">
          <div className="flex items-center justify-between py-2.5">
            <span className="text-[#8B95A1]">응답 지연 시간</span>
            <span className="font-semibold text-[#191F28]">
              {latency !== null ? `${latency} ms` : '-'}
            </span>
          </div>
          <div className="flex items-center justify-between py-2.5">
            <span className="text-[#8B95A1]">최종 점검 시각</span>
            <span className="font-semibold text-[#4E5968]">
              {formatLastCheckedTime(lastChecked)}
            </span>
          </div>
        </div>

        <button
          type="button"
          onClick={checkServerHealth}
          disabled={isChecking}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#F2F4F6] hover:bg-[#E5E8EB] active:scale-[0.99] text-[#191F28] text-xs font-semibold transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isChecking ? 'animate-spin text-[#3182F6]' : 'text-[#4E5968]'}`} />
          <span>{isChecking ? '연결 확인 중...' : '연결 상태 재확인'}</span>
        </button>
      </section>

      {/* 3. 앱 정보 및 안전 안내 */}
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3">
        <h2 className="text-[15px] font-bold text-[#191F28]">앱 정보</h2>

        <div className="divide-y divide-[#F2F4F6] text-xs">
          <div className="flex items-center justify-between py-2.5">
            <span className="text-[#8B95A1]">서비스 명칭</span>
            <span className="font-semibold text-[#191F28]">AssetManager Mobile</span>
          </div>
          <div className="flex items-center justify-between py-2.5">
            <span className="text-[#8B95A1]">앱 버전</span>
            <span className="font-semibold text-[#4E5968] tabular-nums">
              v{currentBuildInfo?.version || import.meta.env.VITE_APP_VERSION || '1.0.0'}
            </span>
          </div>
          <div className="flex items-center justify-between py-2.5">
            <span className="text-[#8B95A1]">실행 모드</span>
            <span className="text-[#3182F6] font-semibold">읽기 전용 (Read-Only)</span>
          </div>
          <Link
            to="/m/changelog"
            className="flex items-center justify-between py-2.5 text-[#191F28] hover:text-[#3182F6] transition-colors"
          >
            <span className="text-[#8B95A1]">업데이트 내역</span>
            <span className="flex items-center gap-1 font-semibold text-[#4E5968]">
              <span>변경 이력 보기</span>
              <ChevronRight className="w-3.5 h-3.5 text-[#8B95A1]" />
            </span>
          </Link>
          <a
            href="/guide"
            className="flex items-center justify-between py-2.5 rounded text-[#191F28] hover:text-[#3182F6] transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[#3182F6]"
          >
            <span className="text-[#8B95A1]">사용법 안내</span>
            <span className="flex items-center gap-1 font-semibold text-[#4E5968]">
              <span>매뉴얼 보기</span>
              <ChevronRight className="w-3.5 h-3.5 text-[#8B95A1]" aria-hidden="true" />
            </span>
          </a>
        </div>

        {updateStatusMeta && (
          <div className="flex items-center justify-between text-xs px-1" role="status" aria-live="polite">
            <span className="text-[#8B95A1]">업데이트 상태</span>
            <span className={`font-semibold ${updateStatusMeta.className}`}>
              {updateStatusMeta.label(availableVersion)}
            </span>
          </div>
        )}

        {updateStatus === 'update-available' || updateStatus === 'applying' ? (
          <button
            type="button"
            onClick={() => {
              void applyUpdate({ manual: true });
            }}
            disabled={updateStatus === 'applying'}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#3182F6] hover:bg-[#1B64DA] active:scale-[0.99] text-white text-xs font-semibold transition-all disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${updateStatus === 'applying' ? 'animate-spin' : ''}`} />
            <span>{updateStatus === 'applying' ? '업데이트 적용 중...' : '지금 업데이트'}</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => {
              void checkForUpdate({ manual: true, reason: 'manual' });
            }}
            disabled={updateStatus === 'checking'}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#F2F4F6] hover:bg-[#E5E8EB] active:scale-[0.99] text-[#191F28] text-xs font-semibold transition-all disabled:opacity-50"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 ${
                updateStatus === 'checking' ? 'animate-spin text-[#3182F6]' : 'text-[#4E5968]'
              }`}
            />
            <span>{updateStatus === 'checking' ? '확인 중...' : '업데이트 확인'}</span>
          </button>
        )}

        <div className="p-3 rounded-xl bg-[#F9FAFB] text-[11px] text-[#6B7684] leading-relaxed">
          모바일 브라우저 및 PWA 환경에서는 자산 데이터의 안전한 보호를 위해 읽기 전용으로 동작합니다. 계좌 생성, 거래내역 수정 및 DB 관리는 PC 데스크톱 웹 환경을 이용해 주세요.
        </div>

        <LegalLinks
          className="pt-2 border-t border-[#F2F4F6] flex items-center justify-center gap-3 text-xs text-[#6B7684]"
          linkClassName="hover:text-[#191F28] hover:underline underline-offset-2"
        />
      </section>

      {/* 4. 연결된 OAuth 앱 관리 */}
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Link2 className="w-4 h-4 text-[#3182F6]" />
            <h2 className="text-[15px] font-bold text-[#191F28]">연결된 OAuth 앱</h2>
          </div>
          <button
            type="button"
            onClick={loadOAuthConnections}
            disabled={oauthLoading}
            className="text-[11px] font-semibold text-[#3182F6] hover:underline disabled:opacity-50"
          >
            새로고침
          </button>
        </div>

        {oauthError && (
          <div className="p-2.5 rounded-xl bg-[#FFF0F1] text-[#F04452] text-xs">
            {oauthError}
          </div>
        )}

        {oauthLoading ? (
          <div className="text-xs text-[#8B95A1] py-2">OAuth 연결 목록을 불러오는 중...</div>
        ) : oauthConnections.length === 0 ? (
          <div className="text-xs text-[#8B95A1] py-2">연결된 OAuth 앱이 없습니다.</div>
        ) : (
          <ul className="space-y-2">
            {oauthConnections.map((conn) => (
              <li
                key={conn.id}
                className="p-3 rounded-xl bg-[#F9FAFB] border border-[#E5E8EB]/80 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-xs font-bold text-[#191F28] truncate">
                      {conn.client_name}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${
                        conn.is_revoked
                          ? 'bg-[#E5E8EB] text-[#6B7684]'
                          : 'bg-[#E8F8F2] text-[#00A870]'
                      }`}
                    >
                      {conn.is_revoked ? '폐기됨' : '활성'}
                    </span>
                  </div>
                  {!conn.is_revoked && (
                    <button
                      type="button"
                      aria-label={`${conn.client_name} 연결 해제`}
                      disabled={revokingId === conn.id}
                      onClick={() => handleRevokeOAuthConnection(conn)}
                      className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#FFF0F1] hover:bg-[#FFE2E4] text-[#F04452] text-[11px] font-semibold shrink-0 disabled:opacity-50"
                    >
                      <Unlink className="w-3 h-3" />
                      연결 해제
                    </button>
                  )}
                </div>
                <div className="text-[11px] text-[#6B7684] space-y-0.5">
                  <div>생성: {formatDateTime(conn.created_at)}</div>
                  <div>마지막 사용: {formatDateTime(conn.last_used_at, '사용 기록 없음')}</div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 5. 계정 및 로그아웃 */}
      <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3">
        <h2 className="text-[15px] font-bold text-[#191F28]">계정 및 세션</h2>
        {user?.email && (
          <div className="flex items-center justify-between text-xs py-1">
            <span className="text-[#8B95A1]">로그인 계정</span>
            <span className="font-semibold text-[#191F28] truncate max-w-[200px]">{user.email}</span>
          </div>
        )}
        {user?.role && (
          <div className="flex items-center justify-between text-xs py-1">
            <span className="text-[#8B95A1]">현재 권한</span>
            <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase ${
              isViewer ? 'bg-amber-100 text-amber-700' : 'bg-[#E8F3FF] text-[#3182F6]'
            }`}>
              {user.role}
            </span>
          </div>
        )}
        {devRoleSwitcherEnabled && (
          <button
            type="button"
            onClick={() => switchDevRole(isViewer ? 'admin' : 'viewer')}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#F2F4F6] hover:bg-[#E5E8EB] active:scale-[0.99] text-[#191F28] text-xs font-semibold transition-all"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>{isViewer ? 'Admin으로 전환' : 'Viewer로 전환'}</span>
          </button>
        )}
        <button
          type="button"
          onClick={logout}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#FFF0F1] hover:bg-[#FFE2E4] active:scale-[0.99] text-[#F04452] text-xs font-semibold transition-all"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>로그아웃</span>
        </button>
      </section>
    </div>
  );
}
