import LegalPageLayout from '../components/legal/LegalPageLayout';
import { LEGAL_CONTACT_EMAIL } from '../components/legal/LegalLinks';

/**
 * 서비스 약관 공개 페이지 (`/terms`)
 */
export default function TermsOfServicePage() {
  return (
    <LegalPageLayout
      title="서비스 약관"
      subtitle="AssetManager 이용 조건, 접근 권한 및 면책 사항을 안내합니다."
      currentPath="/terms"
    >
      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">1. 목적 및 서비스 성격</h2>
        <p>
          본 약관은 AssetManager(이하 &ldquo;서비스&rdquo;)가 제공하는 개인 자산·포트폴리오·지출 기록 및 분석 기능의
          이용 조건과 절차에 관한 기본 사항을 규정합니다. 본 서비스는 개인 및 사전 승인된 이용자를 위한 비공개 웹
          애플리케이션입니다.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">2. 이용 자격 및 접근 제어</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>서비스는 운영자가 사전에 승인하여 화이트리스트에 등록한 Google 계정에 한해 이용할 수 있습니다.</li>
          <li>
            운영자는 보안 유지 및 운영상의 필요에 따라 이용자의 역할(<code>admin</code> / <code>viewer</code>)을
            조정하거나 접근 권한을 회수할 수 있습니다.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">3. 투자 자문 아님 및 면책 조항</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>
            서비스가 제공하는 시세, 수익률, 리스크 지표, 자산배분 및 복리 시뮬레이션 결과는 단순 참고용 정보이며
            어떠한 경우에도 투자 자문, 매매 권유 또는 금융 상품 추천에 해당하지 않습니다.
          </li>
          <li>
            모든 투자 판단과 그에 따른 손익의 책임은 전적으로 이용자 본인에게 있으며, 운영자는 외부 시세 제공자의
            데이터 지연·누락·오류 또는 서비스 이용 결과로 발생한 손해에 대해 책임을 지지 않습니다.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">4. 이용자의 금지 행위</h2>
        <p>이용자는 다음 각 호의 행위를 하여서는 안 됩니다.</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>타인의 계정을 도용하거나 허가되지 않은 방식으로 서비스에 접근·인증 우회를 시도하는 행위</li>
          <li>비정상적인 자동화 요청, 과도한 트래픽 유발 등 서버의 안정적 운영을 저해하는 행위</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-slate-900">5. 서비스 변경·중단 및 문의처</h2>
        <p>
          운영자는 시스템 점검, 기능 개선 또는 운영 사정에 따라 서비스의 전부 또는 일부를 변경하거나 중단할 수
          있습니다. 약관 및 서비스 이용과 관련한 문의는{' '}
          <a
            href={`mailto:${LEGAL_CONTACT_EMAIL}`}
            className="text-blue-600 hover:underline font-medium"
          >
            {LEGAL_CONTACT_EMAIL}
          </a>
          으로 연락해 주시기 바랍니다.
        </p>
      </section>
    </LegalPageLayout>
  );
}
