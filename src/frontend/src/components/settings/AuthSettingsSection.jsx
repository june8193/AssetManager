import React, { useEffect, useState } from 'react';
import { Shield, Save, Key, Copy, Check, UserPlus, X } from 'lucide-react';
import { systemService } from '../../services/systemService';
import { useAuth } from '../../contexts/AuthContext';
import { useConfirm } from '../../contexts/ConfirmContext';
import OAuthManagementSection from './OAuthManagementSection';

/**
 * 이메일 화이트리스트(관리자/뷰어) 편집 섹션 컴포넌트
 */
const WhitelistSection = ({
  title,
  hint,
  placeholder,
  addLabel,
  emails,
  inputValue,
  onInputChange,
  onAdd,
  onRemove,
  protectedEmail = null,
}) => (
  <div className="space-y-3">
    <div className="flex items-center justify-between">
      <label className="text-xs font-semibold text-slate-700">{title}</label>
      <span className="text-xs text-slate-400">{hint}</span>
    </div>
    <div className="flex gap-2">
      <input
        type="email"
        value={inputValue}
        onChange={(e) => onInputChange(e.target.value)}
        placeholder={placeholder}
        className="flex-1 px-3 py-1.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:outline-none"
      />
      <button
        type="button"
        onClick={onAdd}
        className="flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200"
      >
        <UserPlus className="w-3.5 h-3.5" />
        {addLabel}
      </button>
    </div>
    <ul className="space-y-1.5">
      {emails.map((email) => {
        const isSelf = Boolean(protectedEmail && email.toLowerCase() === protectedEmail);
        return (
          <li
            key={email}
            className="flex items-center justify-between px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-sm"
          >
            <div className="flex items-center gap-2 min-w-0">
              <span className="font-mono text-xs text-slate-700 truncate">{email}</span>
              {isSelf && (
                <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-indigo-100 text-indigo-700">
                  본인
                </span>
              )}
            </div>
            <button
              type="button"
              aria-label={`${email} 제거`}
              disabled={isSelf}
              onClick={() => onRemove(email)}
              className={`p-1 rounded transition-colors ${
                isSelf
                  ? 'text-slate-300 cursor-not-allowed'
                  : 'text-slate-400 hover:text-rose-600 hover:bg-rose-50'
              }`}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </li>
        );
      })}
    </ul>
  </div>
);

/**
 * 데스크탑 시스템 설정 내 접근 권한 및 인증 관리([auth]) 섹션 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {Object|null} props.initialAuth - 서버에서 조회한 [auth] 설정 상태
 * @param {Function} props.onSettingsUpdated - 설정 응답 갱신 콜백
 * @param {Function} props.onSuccess - 성공 메시지 표시 콜백
 * @param {Function} props.onError - 오류 메시지 표시 콜백
 */
const AuthSettingsSection = ({ initialAuth, onSettingsUpdated, onSuccess, onError }) => {
  const { user: currentUser } = useAuth();
  const { confirm } = useConfirm();
  const [savingWhitelist, setSavingWhitelist] = useState(false);
  const [rotatingKey, setRotatingKey] = useState(false);
  const [authState, setAuthState] = useState({
    google_client_id: '',
    google_client_secret_masked: '',
    oauth_configured: false,
    admin_emails: [],
    viewer_emails: [],
    mcp_api_key_masked: '',
    mcp_api_key_configured: false,
  });
  const [newAdminEmail, setNewAdminEmail] = useState('');
  const [newViewerEmail, setNewViewerEmail] = useState('');
  const [issuedMcpKey, setIssuedMcpKey] = useState(null);
  const [copiedMcpKey, setCopiedMcpKey] = useState(false);

  useEffect(() => {
    if (!initialAuth) return;
    setAuthState({
      google_client_id: initialAuth.google_client_id || '',
      google_client_secret_masked: initialAuth.google_client_secret_masked || '',
      oauth_configured: Boolean(initialAuth.oauth_configured),
      admin_emails: Array.isArray(initialAuth.admin_emails) ? initialAuth.admin_emails : [],
      viewer_emails: Array.isArray(initialAuth.viewer_emails) ? initialAuth.viewer_emails : [],
      mcp_api_key_masked: initialAuth.mcp_api_key_masked || '',
      mcp_api_key_configured: Boolean(initialAuth.mcp_api_key_configured),
    });
  }, [initialAuth]);

  const currentUserEmail = currentUser?.email ? currentUser.email.trim().toLowerCase() : null;

  /**
   * 화이트리스트 목록에 이메일을 추가합니다.
   */
  const handleAddWhitelistEmail = (targetKey, rawEmail, clearInput) => {
    const cleaned = rawEmail.trim().toLowerCase();
    if (!cleaned || !cleaned.includes('@')) {
      onError('올바른 이메일 주소를 입력해주세요.');
      return;
    }
    onError(null);
    setAuthState((prev) => {
      if (prev[targetKey].includes(cleaned)) return prev;
      return {
        ...prev,
        [targetKey]: [...prev[targetKey], cleaned],
      };
    });
    clearInput('');
  };

  /**
   * 화이트리스트 목록에서 이메일을 제거합니다 (본인 Admin 이메일은 차단).
   */
  const handleRemoveWhitelistEmail = (targetKey, emailToRemove) => {
    if (
      targetKey === 'admin_emails' &&
      currentUserEmail &&
      emailToRemove.trim().toLowerCase() === currentUserEmail
    ) {
      onError('현재 로그인한 관리자 본인의 이메일은 제거할 수 없습니다.');
      return;
    }
    setAuthState((prev) => ({
      ...prev,
      [targetKey]: prev[targetKey].filter((item) => item !== emailToRemove),
    }));
  };

  /**
   * 이메일 화이트리스트 저장
   */
  const handleSaveWhitelist = async () => {
    try {
      setSavingWhitelist(true);
      onError(null);
      onSuccess(null);
      const res = await systemService.updateAuthWhitelist({
        admin_emails: authState.admin_emails,
        viewer_emails: authState.viewer_emails,
      });
      onSettingsUpdated(res);
      onSuccess('이메일 화이트리스트가 저장되었습니다.');
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || '화이트리스트 저장 중 오류가 발생했습니다.';
      onError(msg);
    } finally {
      setSavingWhitelist(false);
    }
  };

  /**
   * MCP API Key 원클릭 발급/재발급
   */
  const handleRotateMcpApiKey = async () => {
    if (authState.mcp_api_key_configured) {
      const confirmed = await confirm({
        title: 'MCP API Key 재발급',
        message: 'MCP API Key를 재발급하시겠습니까?\n기존 키는 즉시 무효화되며 원격 MCP 설정을 새 키로 업데이트해야 합니다.',
        confirmLabel: '재발급',
        destructive: true,
      });
      if (!confirmed) return;
    }

    try {
      setRotatingKey(true);
      onError(null);
      onSuccess(null);
      setCopiedMcpKey(false);
      const res = await systemService.rotateMcpApiKey();
      setIssuedMcpKey(res.mcp_api_key);
      setAuthState((prev) => ({
        ...prev,
        mcp_api_key_masked: res.mcp_api_key_masked,
        mcp_api_key_configured: Boolean(res.mcp_api_key_configured),
      }));
      onSuccess('새 MCP API Key가 발급되었습니다. 아래 원문을 안전하게 복사해 주세요.');
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'MCP API Key 발급 중 오류가 발생했습니다.';
      onError(msg);
    } finally {
      setRotatingKey(false);
    }
  };

  /**
   * 발급된 1회성 MCP API Key 클립보드 복사
   */
  const handleCopyMcpApiKey = async () => {
    if (!issuedMcpKey) return;
    try {
      await navigator.clipboard.writeText(issuedMcpKey);
      setCopiedMcpKey(true);
    } catch {
      onError('클립보드 복사에 실패했습니다. 직접 선택하여 복사해주세요.');
    }
  };

  return (
    <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <Shield className="w-5 h-5 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-800">접근 권한 및 인증 관리 ([auth])</h2>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span
            className={`px-2.5 py-1 rounded-full font-medium ${
              authState.oauth_configured
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : 'bg-amber-50 text-amber-700 border border-amber-200'
            }`}
          >
            {authState.oauth_configured ? 'Google OAuth 설정 완료' : 'Google OAuth 미설정'}
          </span>
          {authState.google_client_secret_masked && (
            <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 font-mono">
              {authState.google_client_secret_masked}
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <WhitelistSection
          title="관리자 이메일 (admin_emails)"
          hint="전체 설정·편집 권한"
          placeholder="관리자 이메일 추가"
          addLabel="관리자 추가"
          emails={authState.admin_emails}
          inputValue={newAdminEmail}
          onInputChange={setNewAdminEmail}
          onAdd={() => handleAddWhitelistEmail('admin_emails', newAdminEmail, setNewAdminEmail)}
          onRemove={(email) => handleRemoveWhitelistEmail('admin_emails', email)}
          protectedEmail={currentUserEmail}
        />
        <WhitelistSection
          title="뷰어 이메일 (viewer_emails)"
          hint="조회·시뮬레이션 전용"
          placeholder="뷰어 이메일 추가"
          addLabel="뷰어 추가"
          emails={authState.viewer_emails}
          inputValue={newViewerEmail}
          onInputChange={setNewViewerEmail}
          onAdd={() => handleAddWhitelistEmail('viewer_emails', newViewerEmail, setNewViewerEmail)}
          onRemove={(email) => handleRemoveWhitelistEmail('viewer_emails', email)}
        />
      </div>

      <div className="flex justify-end border-t border-slate-100 pt-3">
        <button
          type="button"
          onClick={handleSaveWhitelist}
          disabled={savingWhitelist}
          className="flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <Save className="w-3.5 h-3.5" />
          {savingWhitelist ? '저장 중...' : '화이트리스트 저장'}
        </button>
      </div>

      {/* MCP API Key 관리 */}
      <div className="border-t border-slate-100 pt-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-0.5">
            <div className="text-xs font-semibold text-slate-700">MCP API Key (X-API-Key)</div>
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span>현재 키:</span>
              <span className="font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                {authState.mcp_api_key_configured ? authState.mcp_api_key_masked : '미발급'}
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRotateMcpApiKey}
            disabled={rotatingKey}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          >
            <Key className="w-3.5 h-3.5" />
            {authState.mcp_api_key_configured ? 'MCP API Key 재발급' : 'MCP API Key 발급'}
          </button>
        </div>

        {issuedMcpKey && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-amber-800">
                새 MCP API Key (이 창을 닫으면 다시 확인할 수 없습니다)
              </span>
              <button
                type="button"
                onClick={() => setIssuedMcpKey(null)}
                aria-label="발급된 키 닫기"
                className="text-amber-700 hover:text-amber-900"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex items-center gap-2">
              <code className="flex-1 px-2.5 py-1.5 rounded bg-white border border-amber-200 font-mono text-xs text-slate-800 break-all">
                {issuedMcpKey}
              </code>
              <button
                type="button"
                onClick={handleCopyMcpApiKey}
                className="flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-amber-600 text-white hover:bg-amber-700 shrink-0"
              >
                {copiedMcpKey ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedMcpKey ? '복사됨' : '키 복사'}
              </button>
            </div>
          </div>
        )}
      </div>

      <OAuthManagementSection onSuccess={onSuccess} onError={onError} />
    </div>
  );
};

export default AuthSettingsSection;
