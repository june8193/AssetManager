import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { PastTransactionWarningModal } from './PastTransactionWarningModal';

describe('PastTransactionWarningModal', () => {
  it('열릴 때 네이티브 <dialog>로 렌더링되고 중복 role/aria-modal 없이 제목과 연결되며 안전 버튼(취소)에 포커스가 놓인다', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const onOpenRecalculate = vi.fn();

    render(
      <PastTransactionWarningModal
        isOpen={true}
        title="과거 거래 삭제 확인"
        actionType="삭제"
        transactionDate="2026-06-10"
        latestSnapshotDate="2026-08-01"
        onConfirm={onConfirm}
        onCancel={onCancel}
        onOpenRecalculate={onOpenRecalculate}
      />
    );

    const dialog = screen.getByRole('dialog', { name: '과거 거래 삭제 확인' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).toHaveAttribute('data-testid', 'past-tx-warning-modal');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');

    const cancelBtn = screen.getByTestId('past-tx-cancel-btn');
    expect(cancelBtn).toHaveFocus();

    fireEvent.click(screen.getByRole('button', { name: '스냅샷 일괄 재계산 바로 열기' }));
    expect(onOpenRecalculate).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('past-tx-confirm-btn'));
    expect(onConfirm).toHaveBeenCalledTimes(1);

    fireEvent.click(cancelBtn);
    expect(onCancel).toHaveBeenCalledTimes(1);

    dialog.close();
    expect(onCancel).toHaveBeenCalledTimes(2);
  });

  it('닫힌 상태에서는 dialog 역할과 testid가 노출되지 않는다', () => {
    render(
      <PastTransactionWarningModal
        isOpen={false}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByTestId('past-tx-warning-modal')).not.toBeInTheDocument();
  });
});
