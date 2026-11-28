// @vitest-environment node
import { describe, it, expect, afterEach } from 'vitest';
import { snapshotService } from './snapshotService';
import { installFakeFetch } from '../test/fakeHttp';
import { makeLatestSnapshotDate } from '../test/fixtures';

describe('snapshotService', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  describe('스냅샷 위저드 초기화 파사드', () => {
    it('fetchWizardInitData: 계좌 목록, 최근 스냅샷 일자, 환율 정보를 병렬 로드해 기준일 환율을 매칭한다', async () => {
      const mockAccounts = [{ id: 1, name: '증권1', is_active: true, account_type: 'BROKERAGE' }];
      const mockRates = [
        { date: '2026-08-17', rate: 1345.5 },
        { date: '2026-08-16', rate: 1340.0 },
      ];

      fakeHttp = installFakeFetch({
        'GET /api/db/accounts': mockAccounts,
        'GET /api/db/snapshots/latest': makeLatestSnapshotDate('2026-07-31'),
        'GET /api/exchange/rates': mockRates,
      });

      const data = await snapshotService.fetchWizardInitData('2026-08-17');

      expect(data).toEqual({
        accounts: mockAccounts,
        latestSnapshotDate: '2026-07-31',
        exchangeRates: mockRates,
        exchangeRate: '1345.5',
      });
    });

    it('fetchWizardInitData: 해당 날짜 환율이 없으면 최신 환율 또는 기본값을 적용한다', async () => {
      const mockRates = [{ date: '2026-08-16', rate: 1340.0 }];

      fakeHttp = installFakeFetch({
        'GET /api/db/accounts': [],
        'GET /api/db/snapshots/latest': makeLatestSnapshotDate(null),
        'GET /api/exchange/rates': mockRates,
      });

      const data = await snapshotService.fetchWizardInitData('2026-08-20');
      expect(data.exchangeRate).toBe('1340');
      expect(data.latestSnapshotDate).toBeNull();
    });
  });
});
