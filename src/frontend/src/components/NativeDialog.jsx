import React, { useEffect, useLayoutEffect, useRef } from 'react';

/**
 * 포인터 좌표가 `<dialog>` 박스의 바깥 영역인지 판정합니다.
 *
 * `event.target === dialog` 검사는 다이얼로그 내부 패딩이나 자식 간 간격 클릭에도
 * 오탐할 수 있으므로 `getBoundingClientRect()` 좌표 범위로 비교합니다.
 *
 * @param {PointerEvent} event - 포인터 이벤트
 * @param {HTMLDialogElement} dialog - 대상 다이얼로그 요소
 * @returns {boolean} 다이얼로그 박스 바깥이면 true
 */
function isOutsideDialog(event, dialog) {
  const rect = dialog.getBoundingClientRect();
  return (
    event.clientX < rect.left ||
    event.clientX > rect.right ||
    event.clientY < rect.top ||
    event.clientY > rect.bottom
  );
}

/**
 * 네이티브 `<dialog>` 기반 공용 모달 래퍼 컴포넌트입니다.
 *
 * `showModal()` / `close()` 생명주기, top-layer, 자동 포커스 트랩·복원, 배경 `inert`,
 * `Esc`·모바일 뒤로가기 닫기, `closedby="any"` 및 Safari 좌표 판정 폴백을 일원화합니다.
 *
 * @param {Object} props
 * @param {boolean} props.isOpen - 모달 열림 여부
 * @param {Function} [props.onClose] - 모달이 닫힐 때 호출될 콜백
 * @param {'any'|'none'} [props.closedBy='any'] - 닫힘 정책 (기본값: 바깥 클릭·Esc 허용, 'none': 닫힘 차단)
 * @param {string} [props.ariaLabel] - 제목 요소가 없을 때 사용하는 접근성 라벨
 * @param {string} [props.ariaLabelledBy] - 제목 요소의 `id`와 연결하는 접근성 속성
 * @param {string} [props.className=''] - `<dialog>` 본체(카드/시트) 스타일 클래스
 * @param {string} [props.data-testid] - 열림 상태에서만 부여할 테스트 식별자
 * @param {React.ReactNode} [props.children] - 모달 내부 콘텐츠
 */
export default function NativeDialog({
  isOpen = false,
  onClose,
  closedBy = 'any',
  ariaLabel,
  ariaLabelledBy,
  className = '',
  children,
  'data-testid': testId,
  ...rest
}) {
  const dialogRef = useRef(null);
  const onCloseRef = useRef(onClose);
  // HTML 명세상 dialog.close()의 close 이벤트는 비동기 큐잉되므로 빠른 true->false->true 전환 시
  // 이전 prop 주도 close 이벤트가 새 열림 상태를 오닫힘시키지 않도록 카운터로 소비합니다.
  const pendingPropCloseCountRef = useRef(0);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen) {
      if (!dialog.open && typeof dialog.showModal === 'function') {
        dialog.showModal();
      }
    } else if (dialog.open && typeof dialog.close === 'function') {
      pendingPropCloseCountRef.current += 1;
      dialog.close();
    }
  }, [isOpen]);

  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    return () => {
      if (dialog?.open && typeof dialog.close === 'function') {
        pendingPropCloseCountRef.current += 1;
        dialog.close();
      }
    };
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;

    const handleClose = () => {
      dialog.returnValue = '';
      if (pendingPropCloseCountRef.current > 0) {
        pendingPropCloseCountRef.current -= 1;
        return;
      }
      onCloseRef.current?.();
    };

    dialog.addEventListener('close', handleClose);
    return () => {
      dialog.removeEventListener('close', handleClose);
    };
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || !isOpen || closedBy !== 'none') return undefined;

    // closedby="none" 미지원 브라우저(Safari 등)에서도 Esc 닫힘을 차단
    const handleCancel = (event) => {
      event.preventDefault();
    };

    dialog.addEventListener('cancel', handleCancel);
    return () => {
      dialog.removeEventListener('cancel', handleCancel);
    };
  }, [isOpen, closedBy]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || !isOpen || closedBy !== 'any') return undefined;

    // closedby 미지원 브라우저(Safari 등)용 바깥 클릭 경량 폴백
    const supportsClosedBy =
      typeof HTMLDialogElement !== 'undefined' &&
      'closedBy' in HTMLDialogElement.prototype;
    if (supportsClosedBy) return undefined;

    let pressedOutside = false;

    const handlePointerDown = (event) => {
      pressedOutside = isOutsideDialog(event, dialog);
    };

    const handlePointerUp = (event) => {
      if (pressedOutside && isOutsideDialog(event, dialog)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    const handlePointerCancel = () => {
      pressedOutside = false;
    };

    dialog.addEventListener('pointerdown', handlePointerDown);
    dialog.addEventListener('pointerup', handlePointerUp);
    dialog.addEventListener('pointercancel', handlePointerCancel);

    return () => {
      dialog.removeEventListener('pointerdown', handlePointerDown);
      dialog.removeEventListener('pointerup', handlePointerUp);
      dialog.removeEventListener('pointercancel', handlePointerCancel);
    };
  }, [isOpen, closedBy]);

  return (
    <dialog
      ref={dialogRef}
      closedby={closedBy}
      aria-label={ariaLabel}
      aria-labelledby={ariaLabelledBy}
      data-modal-open={isOpen ? 'true' : undefined}
      data-testid={isOpen ? testId : undefined}
      className={className}
      {...rest}
    >
      {isOpen ? children : null}
    </dialog>
  );
}
