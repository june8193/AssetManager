import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import {
  RiskMetricPopoverTrigger,
  RiskMetricSheetTrigger,
  RiskMetricBottomSheet,
} from './RiskMetricInfo';

describe('RiskMetricInfo', () => {
  let writeTextMock;

  beforeEach(() => {
    writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('RiskMetricPopoverTrigger (PC 팝오버)', () => {
    it('네이티브 popover="auto"와 useId() 고유 ID·popovertarget으로 연결되고 전역 document keydown/mousedown 리스너를 등록하지 않는다', () => {
      const addListenerSpy = vi.spyOn(document, 'addEventListener');
      render(
        <div>
          <RiskMetricPopoverTrigger metricKey="portfolio_vol" />
          <RiskMetricPopoverTrigger metricKey="daily_vol" align="right" />
        </div>
      );

      const trigger1 = screen.getByRole('button', { name: /포트폴리오 내재 변동성 설명 보기/i });
      const trigger2 = screen.getByRole('button', { name: /평소 하루 평균 출렁임 설명 보기/i });

      const targetId1 = trigger1.getAttribute('popovertarget');
      const targetId2 = trigger2.getAttribute('popovertarget');
      expect(targetId1).toBeTruthy();
      expect(targetId2).toBeTruthy();
      expect(targetId1).not.toBe(targetId2);

      const popover1 = document.getElementById(targetId1);
      const popover2 = document.getElementById(targetId2);
      expect(popover1).toHaveAttribute('popover', 'auto');
      expect(popover2).toHaveAttribute('popover', 'auto');
      expect(popover2).toHaveClass('risk-metric-popover--align-end');

      // 전역 keydown/mousedown 수동 리스너가 등록되지 않았는지 확인
      fireEvent.click(trigger1);
      const globalKeyOrMouseCalls = addListenerSpy.mock.calls.filter(
        ([type]) => type === 'keydown' || type === 'mousedown'
      );
      expect(globalKeyOrMouseCalls).toHaveLength(0);
    });

    it('트리거 클릭 시 팝오버가 열리고 개념·계산식과 복사 버튼을 표시하며 다시 클릭하면 닫힌다', () => {
      render(<RiskMetricPopoverTrigger metricKey="portfolio_vol" />);

      const trigger = screen.getByRole('button', { name: /포트폴리오 내재 변동성 설명 보기/i });
      expect(trigger).toHaveAttribute('aria-expanded', 'false');
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

      fireEvent.click(trigger);

      expect(trigger).toHaveAttribute('aria-expanded', 'true');
      const dialog = screen.getByRole('dialog', { name: '포트폴리오 내재 변동성' });
      expect(dialog).toBeInTheDocument();
      expect(dialog).toHaveTextContent('연율화 변동 폭');
      expect(dialog).toHaveTextContent('√(wᵀ · Σ · w)');
      expect(screen.getByRole('button', { name: /설명 복사/i })).toBeInTheDocument();

      fireEvent.click(trigger);
      expect(trigger).toHaveAttribute('aria-expanded', 'false');
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('호버 시 팝오버가 열리고 마우스를 떼면 닫히며, 호버 후 클릭하면 고정된다', () => {
      render(<RiskMetricPopoverTrigger metricKey="daily_vol" />);

      const trigger = screen.getByRole('button', { name: /평소 하루 평균 출렁임 설명 보기/i });
      const wrapper = trigger.parentElement;

      fireEvent.mouseEnter(wrapper);
      expect(screen.getByRole('dialog', { name: '평소 하루 평균 출렁임' })).toBeInTheDocument();

      fireEvent.mouseLeave(wrapper);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

      // 호버 후 클릭 시 고정되어 mouseLeave에도 열려 있어야 함
      fireEvent.mouseEnter(wrapper);
      fireEvent.click(trigger);
      fireEvent.mouseLeave(wrapper);
      expect(screen.getByRole('dialog', { name: '평소 하루 평균 출렁임' })).toBeInTheDocument();
    });

    it('ESC 키, 외부 클릭(light-dismiss), 닫기 버튼(포커스 복원), 포커스 아웃으로 팝오버를 닫을 수 있다', () => {
      render(
        <div>
          <RiskMetricPopoverTrigger metricKey="market_ratio" />
          <button type="button">외부 버튼</button>
        </div>
      );

      const trigger = screen.getByRole('button', { name: /시장 대비 변동성 배수 설명 보기/i });
      const outsideBtn = screen.getByRole('button', { name: '외부 버튼' });

      fireEvent.click(trigger);
      expect(screen.getByRole('dialog')).toBeInTheDocument();

      fireEvent.keyDown(document, { key: 'Escape' });
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

      // 외부 포인터 클릭(light-dismiss)으로 닫힘
      fireEvent.click(trigger);
      expect(screen.getByRole('dialog')).toBeInTheDocument();
      fireEvent.pointerDown(outsideBtn);
      fireEvent.pointerUp(outsideBtn);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

      // 내부 닫기 버튼 클릭 시 닫히고 트리거로 포커스 복원
      fireEvent.click(trigger);
      const closeBtn = screen.getByRole('button', { name: '닫기' });
      expect(closeBtn).toHaveAttribute('popovertarget', trigger.getAttribute('popovertarget'));
      expect(closeBtn).toHaveAttribute('popovertargetaction', 'hide');
      fireEvent.click(closeBtn);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(trigger).toHaveFocus();

      // 포커스가 팝오버 외부로 이동하면 닫힘
      fireEvent.click(trigger);
      expect(screen.getByRole('dialog')).toBeInTheDocument();
      fireEvent.blur(trigger, { relatedTarget: outsideBtn });
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('설명 복사 클릭 시 개념·계산식만 클립보드에 복사하고 복사됨 피드백을 표시한다', async () => {
      render(<RiskMetricPopoverTrigger metricKey="vol_share" />);

      fireEvent.click(screen.getByRole('button', { name: /흔들림 기여도.*설명 보기/i }));
      fireEvent.click(screen.getByRole('button', { name: /설명 복사/i }));

      await waitFor(() => {
        expect(writeTextMock).toHaveBeenCalledTimes(1);
      });
      const copied = writeTextMock.mock.calls[0][0];
      expect(copied).toContain('[흔들림 기여도 (위험 기여 점유율)]');
      expect(copied).toContain('개념:');
      expect(copied).toContain('계산 방법:');
      expect(screen.getByRole('button', { name: /복사됨/i })).toBeInTheDocument();
    });
  });

  describe('RiskMetricSheetTrigger & RiskMetricBottomSheet (모바일 바텀시트)', () => {
    it('트리거 탭 시 onOpen이 해당 metricKey로 호출된다', () => {
      const onOpen = vi.fn();
      render(<RiskMetricSheetTrigger metricKey="mdd_defense" onOpen={onOpen} />);

      fireEvent.click(screen.getByRole('button', { name: /MDD 방어력 설명 보기/i }));
      expect(onOpen).toHaveBeenCalledWith('mdd_defense');
    });

    it('닫기 버튼, 바깥 클릭 폴백, 네이티브 close 이벤트로 바텀시트가 닫힌다', () => {
      const onClose = vi.fn();
      render(<RiskMetricBottomSheet metricKey="accel_buffer" onClose={onClose} />);

      const dialog = screen.getByRole('dialog', { name: '액셀 자산 · 완충 자산 분류 기준' });
      expect(dialog.tagName).toBe('DIALOG');
      expect(dialog).toHaveAttribute('open');
      expect(dialog).not.toHaveAttribute('role');
      expect(dialog).not.toHaveAttribute('aria-modal');

      vi.spyOn(dialog, 'getBoundingClientRect').mockReturnValue({
        left: 0,
        right: 390,
        top: 500,
        bottom: 844,
        width: 390,
        height: 344,
        x: 0,
        y: 500,
        toJSON: () => ({}),
      });

      fireEvent.click(screen.getByRole('button', { name: '닫기' }));
      expect(onClose).toHaveBeenCalledTimes(1);

      fireEvent.pointerDown(dialog, { clientX: 100, clientY: 100 });
      fireEvent.pointerUp(dialog, { clientX: 100, clientY: 100 });
      expect(onClose).toHaveBeenCalledTimes(2);

      // closedBy 폴백에서 dialog.close()가 호출되어 open이 해제되므로 다시 열어 close 이벤트 검증
      dialog.showModal();
      dialog.close();
      expect(onClose).toHaveBeenCalledTimes(3);
    });

    it('바텀시트 내 설명 복사 클릭 시 클립보드에 복사되고 피드백을 표시한다', async () => {
      const onClose = vi.fn();
      render(<RiskMetricBottomSheet metricKey="index_vol" onClose={onClose} />);

      fireEvent.click(screen.getByRole('button', { name: /설명 복사/i }));

      await waitFor(() => {
        expect(writeTextMock).toHaveBeenCalledTimes(1);
      });
      const copied = writeTextMock.mock.calls[0][0];
      expect(copied).toContain('[시장 지수 변동성 (S&P 500 · NASDAQ · KOSPI)]');
      expect(screen.getByRole('button', { name: /복사됨/i })).toBeInTheDocument();
    });
  });
});
