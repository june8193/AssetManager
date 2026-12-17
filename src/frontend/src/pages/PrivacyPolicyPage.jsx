import LegalPageLayout from '../components/legal/LegalPageLayout';
import { LEGAL_CONTACT_EMAIL } from '../components/legal/LegalLinks';

/**
 * 개인정보처리방침 공개 페이지 (`/privacy`)
 */
export default function PrivacyPolicyPage() {
  return (
    <LegalPageLayout
      title="개인정보처리방침"
      subtitle="AssetManager는 사전 승인된 사용자의 개인정보를 최소한으로 수집하며, 안전하게 보호합니다."
      currentPath="/privacy"
    >
      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">1. 서비스 개요</h2>
        <p>
          AssetManager(이하 &ldquo;서비스&rdquo;)는 사전에 승인(화이트리스트 등록)된 이용자를 대상으로 개인 자산,
          포트폴리오, 지출 내역을 관리·분석할 수 있도록 제공하는 비공개 웹 애플리케이션입니다.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">2. 수집하는 개인정보 항목</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>
            <strong>Google OAuth 2.0 로그인 정보</strong> (요청 스코프: <code>openid</code>, <code>email</code>,{' '}
            <code>profile</code>): 이메일 주소, 이메일 인증 여부, 이름, 프로필 이미지 URL
          </li>
          <li>
            <strong>인증 세션 및 보안 쿠키</strong>: 로그인 상태 유지를 위한 <code>HttpOnly</code> 세션 쿠키(서버
            데이터베이스에는 원문이 아닌 SHA-256 해시값으로 저장) 및 OAuth PKCE/<code>state</code> 검증용 단기
            쿠키(최대 10분 유지 후 삭제)
          </li>
          <li>
            <strong>이용자 직접 입력 데이터</strong>: 이용자가 서비스 내에서 직접 등록·업로드하는 계좌, 자산, 거래내역,
            지출 내역(자체 운영 서버의 로컬 SQLite 데이터베이스에만 저장)
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">3. 개인정보의 수집 및 이용 목적</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>화이트리스트 기반 이용자 본인 확인 및 접근 권한(<code>admin</code> / <code>viewer</code>) 부여</li>
          <li>안전한 로그인 세션 유지 및 무단 접근 차단</li>
          <li>자산 현황, 수익률, 리스크 지표 및 지출 분석 기능 제공</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">4. 보유 및 파기 기간</h2>
        <p>
          로그인 세션 정보는 생성일로부터 최대 <strong>180일</strong>(설정된 세션 TTL 기준) 동안 유지되며, 이용자가
          로그아웃하거나 관리자 화이트리스트에서 제외되는 즉시 서버에서 폐기됩니다. 이용자가 개인정보 또는 등록된
          자산·지출 데이터의 삭제를 요청하는 경우 지체 없이 파기합니다.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">
          5. 제3자 제공 및 Google API 사용자 데이터 정책 준수
        </h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>수집한 개인정보는 제3자에게 판매, 임대 또는 공유하지 않으며 광고·마케팅 목적으로 사용하지 않습니다.</li>
          <li>시장 시세 및 환율 등 외부 API 조회 시 이용자의 개인정보나 계정 식별자를 전송하지 않습니다.</li>
          <li>
            Google OAuth를 통해 수신한 정보의 사용 및 처리는{' '}
            <strong>Google API Services User Data Policy</strong>(Limited Use 요구사항 포함)를 준수합니다.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">6. 이용자의 권리 및 행사 방법</h2>
        <p>
          이용자는 언제든지 본인의 개인정보 열람, 정정, 삭제 및 활성 로그인 세션의 즉각 폐기를 요청할 수 있습니다.
          서비스 내 로그아웃 기능을 통해 현재 세션을 즉시 종료할 수 있으며, 추가 요청은 아래 문의처로 접수할 수
          있습니다.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">7. 개인정보 보호 문의처 및 방침 변경</h2>
        <p>
          개인정보 처리와 관련한 문의 및 삭제 요청은{' '}
          <a
            href={`mailto:${LEGAL_CONTACT_EMAIL}`}
            className="text-blue-600 hover:underline font-medium"
          >
            {LEGAL_CONTACT_EMAIL}
          </a>
          으로 연락해 주시기 바랍니다. 본 방침이 변경되는 경우 시행일과 변경 사항을 본 페이지를 통해 안내합니다.
        </p>
      </section>
    </LegalPageLayout>
  );
}
