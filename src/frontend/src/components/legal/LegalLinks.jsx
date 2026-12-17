import React from 'react';
import { Link } from 'react-router-dom';

export const LEGAL_DOCUMENTS = [
  { path: '/privacy', label: '개인정보처리방침' },
  { path: '/terms', label: '서비스 약관' },
];

export const LEGAL_CONTACT_EMAIL = 'june8193@gmail.com';
export const LEGAL_EFFECTIVE_DATE = '2026-12-18';

/**
 * 개인정보처리방침 및 서비스 약관 링크 쌍을 공통 렌더링하는 컴포넌트입니다.
 */
export default function LegalLinks({ className = '', linkClassName = '' }) {
  return (
    <div className={className}>
      {LEGAL_DOCUMENTS.map((doc, index) => (
        <React.Fragment key={doc.path}>
          {index > 0 && <span aria-hidden="true">·</span>}
          <Link to={doc.path} className={linkClassName}>
            {doc.label}
          </Link>
        </React.Fragment>
      ))}
    </div>
  );
}
