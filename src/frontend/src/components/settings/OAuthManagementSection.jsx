import React, { useCallback, useEffect, useState } from 'react';
import { Check, Copy, Link2, Plus, ShieldAlert, Trash2, X } from 'lucide-react';
import { getApiErrorMessage } from '../../services/apiClient';
import { oauthService } from '../../services/oauthService';
import { useConfirm } from '../../contexts/ConfirmContext';
import { formatDateTime } from '../../utils/formatters';

/**
 * 데스크탑 시스템 설정 내 OAuth 2.1 사전 등록 클라이언트 및 전체 사용자 연결 관리 섹션입니다.
 *
 * @param {Object} props
 * @param {Function} props.onSuccess - 성공 메시지 표시 콜백
 * @param {Function} props.onError - 오류 메시지 표시 콜백
 */
const OAuthManagementSection = ({ onSuccess, onError }) => {
  const { confirm } = useConfirm();
  const [clients, setClients] = useState([]);
  const [connections, setConnections] = useState([]);
  const [loading, setLoading] = useState(true);

  const [clientName, setClientName] = useState('');
  const [redirectUrisText, setRedirectUrisText] = useState('');
  const [creatingClient, setCreatingClient] = useState(false);
  const [issuedClient, setIssuedClient] = useState(null);
  const [copiedSecret, setCopiedSecret] = useState(false);

  const loadOAuthAdminData = useCallback(async () => {
    try {
      setLoading(true);
      const [clientList, connectionList] = await Promise.all([
        oauthService.getAdminClients(),
        oauthService.getAdminConnections(),
      ]);
      setClients(Array.isArray(clientList) ? clientList : []);
      setConnections(Array.isArray(connectionList) ? connectionList : []);
    } catch (err) {
      onError(getApiErrorMessage(err, 'OAuth 관리 데이터를 불러오지 못했습니다.'));
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => {
    loadOAuthAdminData();
  }, [loadOAuthAdminData]);

  /**
   * 사전 등록 OAuth 클라이언트를 생성하고 1회성 client_secret을 표시합니다.
   */
  const handleCreateClient = async () => {
    const trimmedName = clientName.trim();
    const redirectUris = redirectUrisText
      .split(/[\n,]+/)
      .map((item) => item.trim())
      .filter(Boolean);

    if (!trimmedName || redirectUris.length === 0) {
      onError('클라이언트 이름과 하나 이상의 Redirect URI를 입력해주세요.');
      return;
    }

    try {
      setCreatingClient(true);
      onError(null);
      onSuccess(null);
      setCopiedSecret(false);
      const created = await oauthService.createAdminClient({
        client_name: trimmedName,
        redirect_uris: redirectUris,
      });
      setIssuedClient(created);
      setClientName('');
      setRedirectUrisText('');
      const refreshedClients = await oauthService.getAdminClients();
      setClients(Array.isArray(refreshedClients) ? refreshedClients : []);
      onSuccess('사전 등록 OAuth 클라이언트가 발급되었습니다.');
    } catch (err) {
      onError(getApiErrorMessage(err, 'OAuth 클라이언트 발급 중 오류가 발생했습니다.'));
    } finally {
      setCreatingClient(false);
    }
  };

  /**
   * 발급된 1회성 client_secret을 클립보드에 복사합니다.
   */
  const handleCopyClientSecret = async () => {
    if (!issuedClient?.client_secret) return;
    try {
      await navigator.clipboard.writeText(issuedClient.client_secret);
      setCopiedSecret(true);
    } catch {
      onError('클립보드 복사에 실패했습니다. 직접 선택하여 복사해주세요.');
    }
  };

  /**
   * 사전 등록 OAuth 클라이언트를 삭제합니다.
   */
  const handleDeleteClient = async (client) => {
    const confirmed = await confirm({
      title: 'OAuth 클라이언트 삭제',
      message: `'${client.client_name}' 클라이언트를 삭제하시겠습니까?\n연결된 모든 OAuth 토큰도 함께 폐기됩니다.`,
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      onError(null);
      onSuccess(null);
      await oauthService.deleteAdminClient(client.client_id);
      await loadOAuthAdminData();
      onSuccess(`'${client.client_name}' 클라이언트가 삭제되었습니다.`);
    } catch (err) {
      onError(getApiErrorMessage(err, 'OAuth 클라이언트 삭제 중 오류가 발생했습니다.'));
    }
  };

  /**
   * 임의 사용자의 OAuth 연결을 강제 해제합니다.
   */
  const handleForceRevokeConnection = async (conn) => {
    const confirmed = await confirm({
      title: 'OAuth 연결 강제 해제',
      message: `${conn.user_email} 사용자의 '${conn.client_name}' 연결을 강제 해제하시겠습니까?`,
      confirmLabel: '강제 해제',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      onError(null);
      onSuccess(null);
      await oauthService.revokeAdminConnection(conn.id);
      const refreshed = await oauthService.getAdminConnections();
      setConnections(Array.isArray(refreshed) ? refreshed : []);
      onSuccess(`'${conn.client_name}' OAuth 연결이 강제 해제되었습니다.`);
    } catch (err) {
      onError(getApiErrorMessage(err, 'OAuth 연결 강제 해제 중 오류가 발생했습니다.'));
    }
  };

  return (
    <div className="border-t border-slate-100 pt-4 space-y-6">
      {/* 1. 사전 등록 OAuth 클라이언트 관리 */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xs font-semibold text-slate-700">사전 등록 OAuth 클라이언트 (수동 연동용)</div>
            <p className="text-[11px] text-slate-400">
              DCR을 지원하지 않는 외부 클라이언트에 Client ID/Secret을 수동 발급합니다.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <input
            type="text"
            value={clientName}
            onChange={(e) => setClientName(e.target.value)}
            placeholder="클라이언트 이름 (예: Custom Claude)"
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
          <input
            type="text"
            value={redirectUrisText}
            onChange={(e) => setRedirectUrisText(e.target.value)}
            placeholder="Redirect URI (쉼표로 여러 개 구분 가능)"
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={handleCreateClient}
            disabled={creatingClient}
            className="flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5" />
            {creatingClient ? '발급 중...' : '클라이언트 발급'}
          </button>
        </div>

        {issuedClient?.client_secret && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-amber-800">
                1회성 Client Secret 발급 완료 (이 창을 닫으면 다시 확인할 수 없습니다)
              </span>
              <button
                type="button"
                onClick={() => setIssuedClient(null)}
                aria-label="발급된 Client Secret 닫기"
                className="text-amber-700 hover:text-amber-900"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="text-xs text-slate-600 font-mono">
              Client ID: {issuedClient.client_id}
            </div>
            <div className="flex items-center gap-2">
              <code className="flex-1 px-2.5 py-1.5 rounded bg-white border border-amber-200 font-mono text-xs text-slate-800 break-all">
                {issuedClient.client_secret}
              </code>
              <button
                type="button"
                onClick={handleCopyClientSecret}
                className="flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-amber-600 text-white hover:bg-amber-700 shrink-0"
              >
                {copiedSecret ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedSecret ? '복사됨' : 'Secret 복사'}
              </button>
            </div>
          </div>
        )}

        {loading ? (
          <div className="text-xs text-slate-400">OAuth 클라이언트 목록을 불러오는 중...</div>
        ) : clients.length === 0 ? (
          <div className="text-xs text-slate-400 py-2">사전 등록된 OAuth 클라이언트가 없습니다.</div>
        ) : (
          <ul className="space-y-2">
            {clients.map((client) => (
              <li
                key={client.client_id}
                className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs"
              >
                <div className="space-y-0.5 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-800">{client.client_name}</span>
                    <span className="font-mono text-[11px] text-slate-500">{client.client_id}</span>
                  </div>
                  <div className="text-[11px] text-slate-500 truncate">
                    Redirect: {(client.redirect_uris || []).join(', ')}
                  </div>
                </div>
                <button
                  type="button"
                  aria-label={`${client.client_name} 삭제`}
                  onClick={() => handleDeleteClient(client)}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-md text-rose-600 hover:bg-rose-50 border border-rose-200 font-medium"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  삭제
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* 2. 전체 사용자 OAuth 연결 관리 */}
      <div className="border-t border-slate-100 pt-4 space-y-3">
        <div className="flex items-center gap-2">
          <Link2 className="w-4 h-4 text-indigo-600" />
          <div className="text-xs font-semibold text-slate-700">전체 사용자 OAuth 연결 현황</div>
        </div>

        {loading ? (
          <div className="text-xs text-slate-400">OAuth 연결 목록을 불러오는 중...</div>
        ) : connections.length === 0 ? (
          <div className="text-xs text-slate-400 py-2">활성 또는 이력이 있는 OAuth 연결이 없습니다.</div>
        ) : (
          <ul className="space-y-2">
            {connections.map((conn) => (
              <li
                key={conn.id}
                className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs"
              >
                <div className="space-y-0.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-800">{conn.client_name}</span>
                    <span className="font-mono text-[11px] text-slate-600">{conn.user_email}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded-full text-[10px] font-semibold ${
                        conn.is_revoked
                          ? 'bg-slate-200 text-slate-600'
                          : 'bg-emerald-100 text-emerald-700'
                      }`}
                    >
                      {conn.is_revoked ? '폐기됨' : '활성'}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    생성: {formatDateTime(conn.created_at)} · 마지막 사용:{' '}
                    {formatDateTime(conn.last_used_at, '사용 기록 없음')}
                  </div>
                </div>
                {!conn.is_revoked && (
                  <button
                    type="button"
                    aria-label={`${conn.client_name} 강제 해제`}
                    onClick={() => handleForceRevokeConnection(conn)}
                    className="flex items-center gap-1 px-2.5 py-1 rounded-md text-rose-600 hover:bg-rose-50 border border-rose-200 font-medium"
                  >
                    <ShieldAlert className="w-3.5 h-3.5" />
                    강제 해제
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
};

export default OAuthManagementSection;
