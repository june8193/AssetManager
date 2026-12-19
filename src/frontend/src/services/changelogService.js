/**
 * 업데이트 내역(Changelog) 조회 서비스 모듈
 */
import { apiClient } from './apiClient';

export const changelogService = {
  /**
   * 서버의 CHANGELOG.md 기반 릴리즈 노트 목록을 조회합니다.
   * @returns {Promise<{ current_version: string, releases: Array<{ version: string, date: string, is_latest: boolean, sections: Array<{ type: string, items: Array<{ title: string, details: string[] }> }> }> }>}
   */
  getChangelog() {
    return apiClient.get('/api/changelog');
  },
};
