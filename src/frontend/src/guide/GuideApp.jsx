// Ticket 02에서 전체 매뉴얼 UI가 이 컴포넌트에 구현됩니다.
export default function GuideApp() {
  return (
    <main className="min-h-screen bg-[#f2f4f6] px-4 py-12 text-[#191f28]">
      <div className="mx-auto max-w-3xl rounded-2xl border border-[#e5e8eb] bg-white p-8 shadow-sm">
        <p className="text-sm font-semibold text-[#3182f6]">AssetManager · 공식 매뉴얼</p>
        <h1 className="mt-2 text-2xl font-bold tracking-tight">AssetManager 공식 사용 매뉴얼</h1>
        <p className="mt-3 text-sm leading-relaxed text-[#4e5968]">
          가족 전용 자산 관리 앱의 시작하기, 홈 화면 추가 방법, 핵심 기능 안내 및 계산 방식 사전을
          제공하는 공개 안내 페이지예요.
        </p>
        <a
          href="/"
          className="mt-6 inline-flex items-center rounded-xl bg-[#3182f6] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1b64da]"
        >
          앱 열기
        </a>
      </div>
    </main>
  );
}
