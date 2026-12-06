# Spec: 리포트 계층 분리(월간 레포 통합) 및 Google Drive 링크 연동

Status: ready-for-agent

## Problem Statement (문제 정의)

자산 점검(`audits`), 종목 가설(`theses`), 투자 원칙(`references`)은 이미 Git 레포지토리 내부 단일 진실 공급원(SSOT)으로 통합되어 있으나, 자산 월간 리포트(`asset_monthly`)와 일간·주간 시황 리포트(국내·미국 4종)는 외부 Google Drive 로컬 마운트(`STORAGE_DIR`)에 분리되어 있다.

일간·주간 시황 리포트는 이미 491건 이상 누적되어 연 600건 이상 생성되므로, 전체를 Git 레포지토리에 통합하면 커밋 노이즈와 진행 중인 개발 브랜치와의 충돌 위험이 크다. 반면 로컬 Google Drive 마운트(`G:\`)가 없는 다른 PC나 세션에서는 기존 리포트를 조회할 수 없는 한계가 있다.

## Solution (해결 방안)

**계층 분리형 모노레포** 아키텍처를 채택하여 리포트의 성격에 따라 저장소와 접근 방식을 분리한다.

- **장기 자산 지식(자산 월간 리포트)**: Git 레포지토리 내부 월간 리포트 저장소로 통합하여 단독 저장하고, 텔레그램 발송 후 생성 파일 1건만 명시적으로 스테이징하여 자동 `git commit & push`한다. 기존에 축적된 월간 리포트 3건(`202608`, `202609`, `202610`)도 레포지토리로 이관한다.
- **고빈도 시장 시황(국내·미국 일간·주간 4종)**: Google Drive(`AssetManager_storage/reports`)에 그대로 유지한다. 정기 생성(쓰기)은 서버 PC 로컬 마운트(`STORAGE_DIR`)로 무인 안정성을 유지하고, 감사·자문·월간 스킬의 조회(읽기)는 로컬 `STORAGE_DIR` 우선 탐색 후 마운트가 없는 환경에서만 레포지토리 내 리포트 인덱스 문서에 명시된 Google Drive 폴더 링크/ID로 `gdrive readonly` 폴백 조회를 수행한다.

## User Stories (사용자 스토리)

1. As an 자산 관리자, I want 기존 및 신규 월간 자산 리포트가 감사·가설 문서와 함께 Git 레포지토리에서 버전 관리되기를, so that 포트폴리오 장기 의사결정 이력을 단일 진실 공급원(SSOT)으로 관리하고 어느 PC에서나 즉시 참조할 수 있다.
2. As an 월간 리포트 자동화 운영자, I want 월간 리포트 생성 및 텔레그램 발송 후 해당 파일만 안전하게 자동 커밋·푸시되기를, so that 별도 수동 커밋 없이도 원격 레포지토리에 월간 리포트가 최신 반영되며 진행 중인 다른 개발 작업과 섞이지 않는다.
3. As an 다중 환경 에이전트 사용자, I want Google Drive 로컬 마운트가 없는 PC에서도 레포지토리에 명시된 Drive 폴더 링크와 `gdrive readonly`를 통해 일간·주간 시황 리포트를 조회할 수 있기를, so that 권한 팝업이나 마운트 설정 없이 감사·자문·월간 보고서를 수행할 수 있다.
4. As an 일간·주간 리포트 스케줄 운영자, I want 고빈도 일간·주간 시황 리포트의 정기 생성(쓰기)은 기존 서버 PC 로컬 마운트 방식을 유지하기를, so that Git 커밋 노이즈나 `gdrive` API 쿼터·쓰기 권한 이슈 없이 무인 스케줄러가 안정적으로 동작한다.
5. As an 프로젝트 아키텍트, I want 리포트 계층 분리와 읽기 전용 Drive 폴백 전략이 ADR-0002로 기록되기를, so that 향후 리포트 저장소 구조 변경 시 일관된 아키텍처 기준을 유지할 수 있다.

## Implementation Decisions (구현 결정사항)

- **저장소 계층 분리 계약**:
  - **월간 자산 리포트**: 레포지토리 내부 월간 리포트 저장소(`Asset_monthly_report_YYYYMM.md` 명명 규칙 유지)에 단독 저장하며 Google Drive 이중 저장은 수행하지 않는다. 기존 Drive의 3건(`202608`, `202609`, `202610`)을 레포지토리로 이관하되 Drive 원본은 아카이브로 유지(삭제 금지)한다.
  - **일간·주간 시황 리포트**: Google Drive `AssetManager_storage/reports`에 유지한다.
- **외부 Drive 링크 SSOT 인덱스**:
  - 레포지토리 내 단일 리포트 인덱스 문서를 두어 월간 리포트 위치와 실제 운영 Google Drive 폴더 ID/URL을 중앙 관리한다(개별 스킬마다 폴더 ID를 중복 하드코딩하지 않는다).
  - 확정된 운영 Google Drive 폴더 ID 및 URL:
    - 루트 (`AssetManager_storage`): `1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg` (`https://drive.google.com/drive/folders/1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg`)
    - 리포트 (`AssetManager_storage/reports`): `1KnP1YfifySxvTQ4b4qindeElUU_jzbsD` (`https://drive.google.com/drive/folders/1KnP1YfifySxvTQ4b4qindeElUU_jzbsD`)
    - 국내 시황 (`korea_market`): `14sO8eTG7gsXmxmxYewh83-bXelh02h38` (`https://drive.google.com/drive/folders/14sO8eTG7gsXmxmxYewh83-bXelh02h38`)
    - 미국 시황 (`us_market`): `1aY2l727Phih_sPuS6_i2aHfRm4xojOVL` (`https://drive.google.com/drive/folders/1aY2l727Phih_sPuS6_i2aHfRm4xojOVL`)
    - 기존 월간 아카이브 (`asset_monthly`): `1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f` (`https://drive.google.com/drive/folders/1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`)
- **읽기 폴백 규칙 (로컬 우선 + `gdrive readonly` 폴백)**:
  - `asset-monthly-report`, `asset-auditor`, `asset-advisor`가 일간·주간 시황을 조회할 때, 먼저 로컬 `STORAGE_DIR` 존재 여부를 확인하여 로컬 파일로 즉시 조회하고, 로컬 경로가 존재하지 않는 환경에서만 인덱스 문서의 폴더 ID로 `gdrive readonly` 조회로 폴백한다. (로컬 우선 정책은 `gdrive` 공용 프로젝트의 일시적 `RATE_LIMIT_EXCEEDED` 위험도 완화한다.)
- **월간 리포트 자동 `git commit & push` 안전장치**:
  - `asset-monthly-report` 스킬은 생성된 월간 리포트 파일 1건만 명시적으로 스테이징한다(`git add .` 절대 금지).
  - 현재 브랜치가 `main`이 아니거나 원격과 충돌하여 `git push`가 실패하면, 강제 푸시(`--force`)나 자동 리베이스·병합을 시도하지 않고 로컬 커밋만 유지한 채 경고 안내로 안전하게 종료한다.
- **기존 설정 및 CLI 유지 (ADR-0001 준수)**:
  - `telegram.storage_dir` 설정 및 로컬 배치 CLI(`get_storage_dir`, `send_telegram`)는 백엔드 텔레그램 봇 재시작 플래그 및 일·주간 리포트 쓰기에 계속 사용되므로 유지한다.
- **ADR-0002 기록**:
  - 이번 계층 분리 및 Drive 읽기 전용 폴백 전략을 `ADR-0002`로 문서화한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 이관된 월간 리포트 무결성, 리포트 인덱스 문서의 폴더 ID·링크 정합성, 3개 스킬의 읽기 폴백·단독 저장·자동 커밋 가드레일 반영 여부, 기존 로컬 배치 CLI 테스트 스위트 회귀 없음.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - 로컬 배치 CLI 테스트 스위트(`tests/test_report_scripts.py`): **Catches** `get_storage_dir` 경로 해석 및 파일 경로 기반 텔레그램 발송(`send_telegram`) 회귀 / **Misses** 실제 Google Drive API 쿼터·인증 및 외부 텔레그램 전송 장애
  - 스킬·문서 정합성 검증(이관 파일 UTF-8 비교, 상대 링크·Drive 폴더 ID·가드레일 문구 점검): **Catches** 깨진 참조, 구 폴더(`Asset_jun_bot_storage`) 혼입, `git add .` 등 위험 지침 누락 / **Misses** LLM 런타임의 지침 해석 편차
- **참고할 기존 테스트 패턴**: `tests/test_report_scripts.py` 및 ADR-0001 문서 형식.

## Out of Scope (범위 제외 사항)

- 일간·주간 시황 리포트 4종(국내·미국 일간/주간)의 Git 레포지토리 통합 또는 쓰기 경로의 `gdrive mutate` 전환.
- Google Drive 기존 `asset_monthly` 원본 파일 삭제.
- `settings.toml.example` 기본값 및 `tests/test_telegram_core.py` 예시 경로 변경(필요 시 별도 정리).
- 로컬 PC의 `settings.toml` 수정(이미 완료되었으며 `.gitignore` 대상).

## Further Notes (기타 참고사항)

- `gdrive` CLI 공용 프로젝트에 일시적 `RATE_LIMIT_EXCEEDED`가 발생할 수 있으므로, 조회 시 불필요한 재귀 호출을 피하고 로컬 마운트 우선 전략을 유지한다.
