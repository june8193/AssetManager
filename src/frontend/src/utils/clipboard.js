/**
 * 텍스트를 시스템 클립보드에 복사합니다.
 * `navigator.clipboard.writeText`를 우선 사용하고, 미지원·권한 실패 시
 * 임시 `<textarea>` + `document.execCommand('copy')` 폴백을 수행합니다.
 *
 * @param {string} text - 복사할 문자열
 * @returns {Promise<boolean>} 복사 성공 여부
 */
export async function copyTextToClipboard(text) {
  if (!text || typeof text !== 'string') {
    return false;
  }

  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // 권한 거부 또는 보안 컨텍스트 미충족 시 폴백으로 진행
    }
  }

  if (typeof document === 'undefined' || typeof document.execCommand !== 'function') {
    return false;
  }

  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.top = '-9999px';
  textarea.style.left = '-9999px';
  textarea.style.opacity = '0';

  document.body.appendChild(textarea);
  textarea.select();

  try {
    return Boolean(document.execCommand('copy'));
  } catch {
    return false;
  } finally {
    document.body.removeChild(textarea);
  }
}
