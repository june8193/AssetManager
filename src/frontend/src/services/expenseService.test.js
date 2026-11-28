import { describe, it, expect, afterEach } from 'vitest';
import { expenseService } from './expenseService';
import { installFakeFetch } from '../test/fakeHttp';
import { makeExpenses } from '../test/fixtures';

describe('expenseService', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  describe('명세서 업로드 FormData 조립', () => {
    it('uploadPreview 호출 시 파일·비밀번호·결제수단 ID를 FormData로 전송한다', async () => {
      const mockFile = new File(['dummy content'], 'statement.xlsx', { type: 'application/vnd.ms-excel' });
      const mockResponse = {
        payment_method: { id: 1, institution: '카카오뱅크' },
        year_month: '2026-08',
        transactions: [],
      };
      fakeHttp = installFakeFetch({
        'POST /api/expenses/upload-preview': mockResponse,
      });

      const res = await expenseService.uploadPreview(mockFile, '950811', 1);

      expect(fakeHttp.requests).toHaveLength(1);
      const formData = fakeHttp.requests[0].rawBody;
      expect(formData).toBeInstanceOf(FormData);
      expect(formData.get('file')).toBe(mockFile);
      expect(formData.get('password')).toBe('950811');
      expect(formData.get('payment_method_id')).toBe('1');
      expect(formData.get('target_year_month')).toBeNull();
      expect(res).toEqual(mockResponse);
    });

    it('uploadPreview 호출 시 targetYearMonth가 제공되면 FormData에 target_year_month를 포함한다', async () => {
      const mockFile = new File(['dummy content'], 'KB거래내역조회_2608.pdf', { type: 'application/pdf' });
      const mockResponse = {
        payment_method: { id: 1, institution: '국민은행' },
        year_month: '2026-08',
        transactions: [],
        other_month_count: 5,
      };
      fakeHttp = installFakeFetch({
        'POST /api/expenses/upload-preview': mockResponse,
      });

      const res = await expenseService.uploadPreview(mockFile, '950913', 1, '2026-08');

      const formData = fakeHttp.requests[0].rawBody;
      expect(formData.get('target_year_month')).toBe('2026-08');
      expect(res).toEqual(mockResponse);
    });
  });

  describe('지출 내역 응답 정규화', () => {
    it('getExpenses가 배열 또는 { expenses } 래핑 응답을 모두 배열로 정규화한다', async () => {
      const items = makeExpenses();
      fakeHttp = installFakeFetch({
        'GET /api/expenses': { expenses: items },
      });

      const res = await expenseService.getExpenses({ year_month: '2026-08' });
      expect(res).toEqual(items);
    });
  });
});
