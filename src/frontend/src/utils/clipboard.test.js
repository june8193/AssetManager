import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { copyTextToClipboard } from './clipboard';

describe('copyTextToClipboard', () => {
  const originalClipboard = navigator.clipboard;
  const originalExecCommand = document.execCommand;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: originalClipboard,
      configurable: true,
    });
    document.execCommand = originalExecCommand;
  });

  it('빈 문자열이나 문자열이 아닌 값은 false를 반환한다', async () => {
    expect(await copyTextToClipboard('')).toBe(false);
    expect(await copyTextToClipboard(null)).toBe(false);
  });

  it('navigator.clipboard.writeText가 지원되면 이를 호출하고 true를 반환한다', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    });

    const result = await copyTextToClipboard('[제목]\n개념: 내용');

    expect(result).toBe(true);
    expect(writeText).toHaveBeenCalledWith('[제목]\n개념: 내용');
  });

  it('navigator.clipboard.writeText가 없거나 실패하면 execCommand("copy") 폴백을 사용한다', async () => {
    const writeText = vi.fn().mockRejectedValue(new Error('Permission denied'));
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    });
    const execCommand = vi.fn().mockReturnValue(true);
    document.execCommand = execCommand;

    const result = await copyTextToClipboard('폴백 복사 텍스트');

    expect(result).toBe(true);
    expect(execCommand).toHaveBeenCalledWith('copy');
  });

  it('clipboard API와 execCommand 모두 실패하면 false를 반환한다', async () => {
    Object.defineProperty(navigator, 'clipboard', {
      value: undefined,
      configurable: true,
    });
    document.execCommand = vi.fn().mockReturnValue(false);

    const result = await copyTextToClipboard('실패 테스트');

    expect(result).toBe(false);
  });
});
