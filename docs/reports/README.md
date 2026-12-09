# 리포트 저장소 및 Google Drive 인덱스 (SSOT)

이 문서는 AssetManager의 **리포트 계층 분리(Tiered Report Storage)** 구조에서 월간 자산 리포트의 레포지토리 저장 경로와, 외부 Google Drive에 보관된 국내·미국 일간/주간 시황 리포트 폴더 ID·URL 및 읽기 전용 조회 절차를 정의하는 단일 진실 공급원(SSOT)입니다.

---

## 1. 계층별 저장 위치

| 리포트 계층 | 대상 리포트 | 저장 위치 (SSOT) | 파일 명명 규칙 | 관리 방식 |
| :--- | :--- | :--- | :--- | :--- |
| **장기 자산 지식** | 자산 월간 리포트 | [`docs/reports/monthly/`](monthly/) | `Asset_monthly_report_YYYYMM.md` | Git 레포지토리 단독 저장 및 버전 관리 (Google Drive 이중 저장 안 함) |
| **고빈도 시장 시황** | 국내·미국 일간/주간 시황 4종 | Google Drive `AssetManager_storage/reports` | `Korea_{daily,weekly}_report_*.md`, `US_{daily,weekly}_report_*.md` | 서버 PC 로컬 마운트(`STORAGE_DIR`) 쓰기 유지, 조회 시 로컬 우선 + `gdrive readonly` 폴백 |
| **개별 종목 주간 점검** | 보유 알파 종목 주간 리포트 | Google Drive `AssetManager_storage/reports/stocks/{TICKER}_{종목명}/` | `{TICKER}_weekly_report_YYYYMMDD.md` | 서버 PC 로컬 마운트(`STORAGE_DIR`) 쓰기 유지, 조회 시 로컬 우선 + `gdrive readonly` 폴백 |

---

## 2. 월간 자산 리포트 목록 (레포지토리 통합)

기존 Google Drive(`asset_monthly`)에 축적되었던 월간 리포트 3건은 UTF-8 무손실 이관되었으며, 이후 신규 월간 리포트도 [`docs/reports/monthly/`](monthly/)에 직접 생성됩니다.

| 기준 연월 | 파일명 | 경로 |
| :---: | :--- | :--- |
| 2026년 8월 | `Asset_monthly_report_202608.md` | [docs/reports/monthly/Asset_monthly_report_202608.md](monthly/Asset_monthly_report_202608.md) |
| 2026년 9월 | `Asset_monthly_report_202609.md` | [docs/reports/monthly/Asset_monthly_report_202609.md](monthly/Asset_monthly_report_202609.md) |
| 2026년 10월 | `Asset_monthly_report_202610.md` | [docs/reports/monthly/Asset_monthly_report_202610.md](monthly/Asset_monthly_report_202610.md) |
| 2026년 11월 | `Asset_monthly_report_202611.md` | [docs/reports/monthly/Asset_monthly_report_202611.md](monthly/Asset_monthly_report_202611.md) |

---

## 3. 외부 Google Drive 폴더 인덱스

실제 운영 중인 Google Drive(`AssetManager_storage`) 폴더 ID와 웹 URL입니다. 개별 스킬 마크다운에 폴더 ID를 중복 하드코딩하지 않고 이 표를 단일 참조 기준으로 사용합니다.

| 구분 | 폴더명 | Google Drive 폴더 ID | Google Drive URL | 비고 |
| :--- | :--- | :--- | :--- | :--- |
| **루트** | `AssetManager_storage` | `1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg` | https://drive.google.com/drive/folders/1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg | 최상위 운영 스토리지 |
| **리포트 루트** | `AssetManager_storage/reports` | `1KnP1YfifySxvTQ4b4qindeElUU_jzbsD` | https://drive.google.com/drive/folders/1KnP1YfifySxvTQ4b4qindeElUU_jzbsD | 시황·종목 리포트 상위 폴더 (`stocks` 하위 계층 포함) |
| **종목 주간 점검** | `stocks/{TICKER}_{종목명}` | `1KnP1YfifySxvTQ4b4qindeElUU_jzbsD` 하위 `stocks` | - | 보유 알파 종목별 주간 모니터링 리포트(`reports/stocks/{TICKER}_{종목명}/`) |
| **국내 시황** | `korea_market` | `14sO8eTG7gsXmxmxYewh83-bXelh02h38` | https://drive.google.com/drive/folders/14sO8eTG7gsXmxmxYewh83-bXelh02h38 | 국내 일간/주간 지수 마감 리포트 |
| **미국 시황** | `us_market` | `1aY2l727Phih_sPuS6_i2aHfRm4xojOVL` | https://drive.google.com/drive/folders/1aY2l727Phih_sPuS6_i2aHfRm4xojOVL | 미국 일간/주간 지수 마감 리포트 |
| **월간 아카이브** | `asset_monthly` | `1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f` | https://drive.google.com/drive/folders/1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f | 이관 완료된 과거 원본 보관용(읽기 전용 아카이브, 삭제 금지·신규 저장 안 함) |

---

## 4. 시황 및 종목 주간 리포트 조회 절차 (로컬 우선 + `gdrive readonly` 폴백)

`asset-monthly-report`, `asset-auditor`, `asset-advisor` 스킬이 국내·미국 일간/주간 시황 리포트 및 보유 알파 종목 주간 리포트(`reports/stocks/{TICKER}_{종목명}/`)를 조회할 때는 반드시 아래 순서로 접근합니다.

### 1단계: 로컬 `STORAGE_DIR` 우선 조회
1. `uv run scripts/get_storage_dir.py`를 실행해 현재 환경의 `STORAGE_DIR` 경로를 확인합니다.
2. `<STORAGE_DIR>/reports/korea_market`, `<STORAGE_DIR>/reports/us_market`, 또는 `<STORAGE_DIR>/reports/stocks/{TICKER}_{종목명}` 디렉터리가 실제로 존재하고 대상 리포트 파일이 있으면, **로컬 파일 시스템에서 직접 읽어 조회**합니다.
   - 로컬 마운트 환경에서 즉시 읽으면 네트워크 지연과 `gdrive` API 쿼터(`RATE_LIMIT_EXCEEDED`) 소모를 방지할 수 있습니다.

### 2단계: `gdrive readonly` 폴백 조회 (로컬 경로 미존재 시에만 실행)
로컬 `STORAGE_DIR`에 `reports/korea_market`, `reports/us_market`, 또는 `reports/stocks/{TICKER}_{종목명}` 디렉터리가 존재하지 않는 환경(Google Drive 마운트 미연결 PC·세션 등)에서만 3절의 폴더 ID를 사용해 `gdrive readonly` CLI로 조회합니다.

- **최신 파일 및 `stocks` 하위 폴더 목록 확인** (불필요한 재귀 호출 없이 `--max` 지정 권장):
  ```powershell
  gdrive readonly ls 14sO8eTG7gsXmxmxYewh83-bXelh02h38 --max 20   # korea_market
  gdrive readonly ls 1aY2l727Phih_sPuS6_i2aHfRm4xojOVL --max 20   # us_market
  gdrive readonly ls 1KnP1YfifySxvTQ4b4qindeElUU_jzbsD --max 20   # reports 루트 (stocks 폴더 ID 확인)
  ```
- **특정 기간/파일명 검색**:
  ```powershell
  gdrive readonly search --parent-id 14sO8eTG7gsXmxmxYewh83-bXelh02h38 --name-contains "202611"
  gdrive readonly search --name-contains "_weekly_report_" --max 30   # 종목별 주간 리포트 검색
  ```
- **파일 내용 다운로드(읽기 전용)**:
  ```powershell
  gdrive readonly download <FILE_ID> --out <임시_파일_경로>
  ```

### 가드레일 (준수 사항)
- **읽기 전용 원칙**: 시황 리포트 조회 시 `gdrive mutate` 명령(업로드·수정·이동·삭제)을 절대 실행하지 않습니다.
- **아카이브 보존**: `asset_monthly` 폴더(`1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`)의 기존 월간 리포트 원본 파일은 삭제하지 않고 아카이브로 유지합니다.
- **일·주간 쓰기 경로 유지**: 일간·주간 시황 리포트 생성 스킬의 쓰기 경로는 기존 서버 PC 로컬 마운트(`STORAGE_DIR`) 방식을 그대로 유지합니다.
