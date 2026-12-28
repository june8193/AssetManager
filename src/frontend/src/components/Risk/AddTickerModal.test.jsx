import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AddTickerModal from './AddTickerModal';
import { apiClient } from '../../services/apiClient';

describe('AddTickerModal', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, 'get').mockImplementation((url, params) => {
      if (url === '/api/watchlist' && params?.country === 'KR') {
        return Promise.resolve([{ country: 'KR', stock_code: '005930', stock_name: '삼성전자' }]);
      }
      if (url === '/api/watchlist' && params?.country === 'US') {
        return Promise.resolve([{ country: 'US', stock_code: 'MSFT', stock_name: 'Microsoft' }]);
      }
      if (url === '/api/stocks/search') {
        return Promise.resolve([{ stock_code: 'AAPL', stock_name: 'Apple Inc.' }]);
      }
      return Promise.resolve([]);
    });
  });

  it('네이티브 <dialog>로 열리고 관심종목 조회·검색·선택 및 닫기·close 이벤트가 동작한다', async () => {
    const onClose = vi.fn();
    const onSelectTicker = vi.fn();

    render(
      <AddTickerModal
        isOpen={true}
        onClose={onClose}
        onSelectTicker={onSelectTicker}
        existingTickers={new Set(['005930'])}
      />
    );

    const dialog = screen.getByRole('dialog', { name: '미보유/관심종목 편입 테스트' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');

    // 관심종목 로드 및 편입
    expect(await screen.findByText('Microsoft')).toBeInTheDocument();
    const samsungBtn = screen.getByText('삼성전자').closest('button');
    expect(samsungBtn).toBeDisabled();

    fireEvent.click(screen.getByText('Microsoft').closest('button'));
    expect(onSelectTicker).toHaveBeenCalledWith('MSFT');
    expect(onClose).toHaveBeenCalledTimes(1);

    // 검색 실행
    fireEvent.change(screen.getByPlaceholderText(/종목명 또는 티커 검색/i), {
      target: { value: 'AAPL' },
    });
    fireEvent.click(screen.getByRole('button', { name: '검색' }));

    await waitFor(() => {
      expect(screen.getByText('Apple Inc.')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Apple Inc.').closest('button'));
    expect(onSelectTicker).toHaveBeenCalledWith('AAPL');
    expect(onClose).toHaveBeenCalledTimes(2);

    // 닫기 버튼 및 네이티브 close 이벤트
    fireEvent.click(screen.getByRole('button', { name: '닫기' }));
    expect(onClose).toHaveBeenCalledTimes(3);

    dialog.close();
    expect(onClose).toHaveBeenCalledTimes(4);
  });

  it('닫힌 상태에서는 dialog가 열리지 않는다', () => {
    render(
      <AddTickerModal
        isOpen={false}
        onClose={vi.fn()}
        onSelectTicker={vi.fn()}
      />
    );

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
