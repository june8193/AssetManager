import { describe, it, expect, afterEach } from 'vitest';
import { changelogService } from './index';
import { installFakeFetch } from '../test/fakeHttp';

describe('changelogService', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('getChangelog 호출 시 GET /api/changelog를 요청하고 응답 데이터를 반환한다', async () => {
    const mockResponse = {
      current_version: '2.16.0',
      releases: [
        {
          version: '2.16.0',
          date: '2026-12-19',
          is_latest: true,
          sections: [
            {
              type: 'Added',
              items: [{ title: '업데이트 내역 추가', details: ['상세 설명'] }],
            },
          ],
        },
      ],
    };

    fakeHttp = installFakeFetch({
      'GET /api/changelog': mockResponse,
    });

    const result = await changelogService.getChangelog();

    expect(fakeHttp.requests).toHaveLength(1);
    expect(fakeHttp.requests[0].method).toBe('GET');
    expect(fakeHttp.requests[0].pathname).toBe('/api/changelog');
    expect(result).toEqual(mockResponse);
  });
});
