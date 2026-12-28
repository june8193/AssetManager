import React from 'react';

/**
 * 스냅샷 위저드 각 단계의 포커스 이동 대상 제목(`<h2>`) 공용 컴포넌트
 * 단계 전환 시 `SnapshotWizardPage`가 `data-wizard-step-heading` 선택자로 포커스를 이동합니다.
 */
export const WizardStepHeading = ({ children, className = 'text-xl font-semibold mb-2', focusTone = 'blue' }) => {
  const focusOutlineClass =
    focusTone === 'emerald'
      ? 'focus-visible:outline-emerald-600'
      : 'focus-visible:outline-blue-600';

  return (
    <h2
      tabIndex={-1}
      data-wizard-step-heading
      className={`${className} focus-visible:outline-2 focus-visible:outline-offset-2 ${focusOutlineClass} rounded`}
    >
      {children}
    </h2>
  );
};
