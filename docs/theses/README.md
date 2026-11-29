# 종목별 투자 가설 저장소 (Investment Theses)

이 디렉터리는 포트폴리오에 편입된 개별 종목들의 **독립적인 펀더멘털 투자 가설(Thesis)**을 체계적으로 기록하고 관리하는 단일 진실 공급원(SSOT)입니다.

---

## 1. 투자 가설 관리 원칙

1. **독립적 팩트 기반**: 매크로 전망, 전문가 의견, 뉴스, 차트 패턴 소음이 아닌 **본인만의 직접적 제품/서비스 경험 및 확인 가능한 실적 지표**에 기반합니다.
2. **사전 정의된 Exit 트리거**: 주가 하락이 매도 사유가 되지 않으며, **가설이 훼손되는 명확한 펀더멘털 조건**을 사전에 정의합니다.
3. **자산 점검(Audit)과의 유기적 연계**:
   - `asset-auditor` 스킬 실행 시 이 디렉터리의 가설 파일들을 자동으로 로드하여 검증합니다.
   - 점검 과정에서 도출된 포지션 조정 및 미래 실행 계획(Action Plan)은 해당 종목 파일에 지속적으로 누적 갱신됩니다.

---

## 2. 파일 명명 규칙 및 템플릿

- **파일명**: `{TICKER}_{종목영문명}.md` (예: `GOOGL_Alphabet.md`, `005930_Samsung_Electronics.md`)

```markdown
# [종목명] ([티커]) 투자 가설 (Investment Thesis)

- **최초 등록일**: YYYY-MM-DD
- **최종 갱신일**: YYYY-MM-DD
- **자산군 분류**: 주식 > 알파(성장) 또는 코어(지수) 또는 배당
- **현재 상태**: 🟢 가설 견고 / 🟡 가설 진화(비중 조절) / 🔴 가설 훼손(Exit 진행)

---

## 1. 핵심 펀더멘털 가설 (Core Thesis)
1. **[핵심 포인트 1]**: 구체적 팩트 및 수직 계열화/독점력 등 논리
2. **[핵심 포인트 2]**: 사용자 경험 및 실적 검증 데이터

## 2. 시장의 우려(소음) vs 투자자 판단
- **시장의 우려**: ...
- **투자자 판단**: ...

## 3. 포지션 관리 및 미래 실행 계획 (Action Plan)
- **현재 운용 전략**: (예: 장기 보유, 반등 시 분할 매도 교체 등)
- **매수/매도/리밸런싱 트리거 조건**:
  - 목표 비중: X%
  - 분할 매매 트리거: ...

## 4. 가설 훼손(Exit) 트리거 조건
1. ...
2. ...

## 5. 회차별 가설 갱신 및 복기 이력
- **YYYY-MM-DD (제N회차 Audit)**: 변경 사항 및 코멘트
```

---

## 3. 등록된 보유 종목 가설 목록

| 티커 | 종목명 | 자산군 | 가설 상태 | 파일 링크 |
| :---: | :--- | :---: | :---: | :--- |
| `GOOGL` | Alphabet Inc. | 주식 > 알파(성장) | 🟢 가설 견고 | [GOOGL_Alphabet.md](file:///c:/localrepo/AssetManager/docs/theses/GOOGL_Alphabet.md) |
| `005930` | 삼성전자 | 주식 > 알파(성장) | 🟡 가설 진화 | [005930_Samsung_Electronics.md](file:///c:/localrepo/AssetManager/docs/theses/005930_Samsung_Electronics.md) |
| `000660` | SK하이닉스 | 주식 > 알파(성장) | 🟡 가설 진화 | [000660_SK_Hynix.md](file:///c:/localrepo/AssetManager/docs/theses/000660_SK_Hynix.md) |
| `KO` | The Coca-Cola Company | 주식 > 알파(성장) *(방어 보완재)* | 🟢 가설 견고 | [KO_Coca_Cola.md](file:///c:/localrepo/AssetManager/docs/theses/KO_Coca_Cola.md) |
| `SOXQ` | Invesco PHLX Semiconductor ETF | 주식 > 알파(성장) | 🟡 가설 진화 | [SOXQ_PHLX_Semiconductor.md](file:///c:/localrepo/AssetManager/docs/theses/SOXQ_PHLX_Semiconductor.md) |
