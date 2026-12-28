/**
 * `happy-dom` 테스트 환경용 네이티브 Popover API 최소 스텁을 설치합니다.
 *
 * 프로덕션 코드에는 폴리필을 추가하지 않으며, Vitest 환경에서만 `showPopover`,
 * `hidePopover`, `togglePopover`, `:popover-open`, `popovertarget` 활성화 및
 * `Esc`·바깥 클릭 light-dismiss 동작을 에뮬레이션합니다.
 *
 * @param {Window} win - 테스트 전역 `window` 객체
 * @param {Function} registerAfterEach - Vitest `afterEach` 등록 함수
 */
export function installHappyDomPopoverStub(win, registerAfterEach) {
  if (!win?.HTMLElement || win.HTMLElement.prototype.showPopover) return;

  const openPopovers = new Set();
  const originalMatches = win.Element.prototype.matches;
  const originalGetComputedStyle = win.getComputedStyle.bind(win);
  let pointerDownTarget = null;

  const dispatchToggle = (el, oldState, newState) => {
    const event = new Event('toggle', { bubbles: false });
    event.oldState = oldState;
    event.newState = newState;
    el.dispatchEvent(event);
  };

  const isAutoPopover = (el) => {
    const attr = el.getAttribute('popover');
    return attr === '' || attr === 'auto';
  };

  const hidePopoverEl = (el) => {
    if (!openPopovers.has(el)) return;
    openPopovers.delete(el);
    dispatchToggle(el, 'open', 'closed');
  };

  const showPopoverEl = (el) => {
    if (!el.hasAttribute('popover') || openPopovers.has(el)) return;
    if (isAutoPopover(el)) {
      for (const other of [...openPopovers]) {
        if (isAutoPopover(other) && !other.contains(el)) {
          hidePopoverEl(other);
        }
      }
    }
    openPopovers.add(el);
    dispatchToggle(el, 'closed', 'open');
  };

  win.HTMLElement.prototype.showPopover = function showPopover() {
    showPopoverEl(this);
  };
  win.HTMLElement.prototype.hidePopover = function hidePopover() {
    hidePopoverEl(this);
  };
  win.HTMLElement.prototype.togglePopover = function togglePopover(force) {
    const nextOpen = typeof force === 'boolean' ? force : !openPopovers.has(this);
    if (nextOpen) {
      showPopoverEl(this);
    } else {
      hidePopoverEl(this);
    }
    return openPopovers.has(this);
  };

  win.Element.prototype.matches = function matches(selector) {
    if (selector === ':popover-open') {
      return openPopovers.has(this);
    }
    return originalMatches.call(this, selector);
  };

  win.getComputedStyle = function getComputedStyle(el, pseudoElt) {
    const style = originalGetComputedStyle(el, pseudoElt);
    if (!pseudoElt && el?.hasAttribute?.('popover') && !openPopovers.has(el)) {
      return new Proxy(style, {
        get(target, prop) {
          if (prop === 'display') return 'none';
          const value = target[prop];
          return typeof value === 'function' ? value.bind(target) : value;
        },
      });
    }
    return style;
  };

  const resolvePopoverTarget = (eventTarget) => {
    const btn = eventTarget?.closest?.('[popovertarget]');
    if (!btn) return null;
    const targetId = btn.getAttribute('popovertarget');
    const target = targetId ? win.document.getElementById(targetId) : null;
    if (!target || !target.hasAttribute('popover')) return null;
    return { btn, target, action: btn.getAttribute('popovertargetaction') || 'toggle' };
  };

  const dismissOutsideAutoPopovers = (target) => {
    for (const popover of [...openPopovers]) {
      if (!isAutoPopover(popover)) continue;
      if (popover.contains(target)) continue;
      const invoker = resolvePopoverTarget(target);
      if (invoker && invoker.target === popover) continue;
      hidePopoverEl(popover);
    }
  };

  const handledClickEvents = new WeakSet();
  const runPopoverClickBehavior = (event, target) => {
    if (event?.type !== 'click' || handledClickEvents.has(event)) return;
    handledClickEvents.add(event);
    if (!event.defaultPrevented && target?.closest) {
      const invoker = resolvePopoverTarget(target);
      if (invoker) {
        if (invoker.action === 'show') {
          showPopoverEl(invoker.target);
        } else if (invoker.action === 'hide') {
          hidePopoverEl(invoker.target);
        } else {
          invoker.target.togglePopover();
        }
        return;
      }
    }
    if (target) {
      dismissOutsideAutoPopovers(target);
    }
  };

  // happy-dom의 HTMLButtonElement는 내부적으로 dispatchEvent를 중첩 호출하므로
  // 최외곽 호출이 끝난 시점의 최종 defaultPrevented 상태로 한 번만 활성화 동작을 실행합니다.
  let buttonDispatchDepth = 0;
  const originalButtonDispatchEvent = win.HTMLButtonElement.prototype.dispatchEvent;
  win.HTMLButtonElement.prototype.dispatchEvent = function dispatchEvent(event) {
    buttonDispatchDepth += 1;
    try {
      const result = originalButtonDispatchEvent.call(this, event);
      if (buttonDispatchDepth === 1) {
        runPopoverClickBehavior(event, this);
      }
      return result;
    } finally {
      buttonDispatchDepth -= 1;
    }
  };

  win.addEventListener('click', (event) => {
    runPopoverClickBehavior(event, event.target);
  });

  win.document.addEventListener('pointerdown', (event) => {
    pointerDownTarget = event.target;
  });

  win.document.addEventListener('pointerup', (event) => {
    if (pointerDownTarget && event.target) {
      dismissOutsideAutoPopovers(event.target);
    }
    pointerDownTarget = null;
  });

  win.document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    const openAutos = [...openPopovers].filter(isAutoPopover);
    const topMost = openAutos[openAutos.length - 1];
    if (topMost) {
      hidePopoverEl(topMost);
    }
  });

  registerAfterEach(() => {
    openPopovers.clear();
    pointerDownTarget = null;
  });
}
