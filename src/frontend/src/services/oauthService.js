/**
 * OAuth 2.1 클라이언트 및 연결 관리 도메인 서비스 모듈
 */
import { apiClient } from './apiClient';

export const oauthService = {
  /**
   * 현재 로그인한 사용자의 OAuth 연결 목록을 조회합니다.
   * @returns {Promise<Array<any>>}
   */
  getMyConnections() {
    return apiClient.get('/api/oauth/connections');
  },

  /**
   * 현재 로그인한 사용자 본인의 특정 OAuth 연결을 즉시 해제합니다.
   * @param {number} connectionId - 연결 ID
   * @returns {Promise<{ status: string, id: number }>}
   */
  revokeMyConnection(connectionId) {
    return apiClient.delete(`/api/oauth/connections/${connectionId}`);
  },

  /**
   * 사전 등록된 OAuth 클라이언트 목록을 조회합니다 (Admin 전용).
   * @returns {Promise<Array<any>>}
   */
  getAdminClients() {
    return apiClient.get('/api/admin/oauth-clients');
  },

  /**
   * 사전 등록 OAuth 클라이언트를 생성하고 1회성 client_secret을 반환합니다 (Admin 전용).
   * @param {{ client_name: string, redirect_uris: string[] }} payload
   * @returns {Promise<any>}
   */
  createAdminClient(payload) {
    return apiClient.post('/api/admin/oauth-clients', payload);
  },

  /**
   * 사전 등록된 OAuth 클라이언트를 삭제합니다 (Admin 전용).
   * @param {string} clientId
   * @returns {Promise<{ status: string, client_id: string }>}
   */
  deleteAdminClient(clientId) {
    return apiClient.delete(`/api/admin/oauth-clients/${encodeURIComponent(clientId)}`);
  },

  /**
   * 전체 사용자의 OAuth 연결 목록을 조회합니다 (Admin 전용).
   * @returns {Promise<Array<any>>}
   */
  getAdminConnections() {
    return apiClient.get('/api/admin/oauth-connections');
  },

  /**
   * 임의의 사용자 OAuth 연결을 강제 해제합니다 (Admin 전용).
   * @param {number} connectionId
   * @returns {Promise<{ status: string, id: number }>}
   */
  revokeAdminConnection(connectionId) {
    return apiClient.delete(`/api/admin/oauth-connections/${connectionId}`);
  },
};
