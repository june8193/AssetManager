# 01 — 클라이언트 로그 수집 API 및 시스템 로그 뷰어 통합

**Spec:** [spec.md](../spec.md)

**What to build:** 백엔드에 `POST /api/client-logs` 배치 수집 엔드포인트와 `backups/logs/client-pwa.log` 로테이션 저장소를 구축하고, 기존 시스템 로그 조회 API(`log_type=client` 포함) 및 시스템 로그 뷰어에서 클라이언트 로그를 바로 조회·필터링할 수 있는 서버 측 엔드투엔드 경로를 완성한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 로그인된 `admin` 및 `viewer` 사용자가 `POST /api/client-logs`로 배치 로그를 전송하면 `202 Accepted`(또는 `200`)와 수용 건수를 반환하고, 미인증 요청은 `401 Unauthorized`로 차단한다.
- [ ] `viewer` 사용자는 로그 전송(`POST /api/client-logs`)만 가능하고, 로그 파일 목록·내용 조회(`/api/v1/system/logs/*`) 접근 시에는 기존과 동일하게 `403 Forbidden`을 유지한다.
- [ ] 배치당 최대 건수(50건), 필드 최대 길이, 허용 로그 레벨(`INFO`/`WARN`/`ERROR`), 개행·제어문자 정규화(1건 = 1라인 로그 인젝션 방지)를 강제하고, 사용자/IP 기준 Rate Limit 초과 시 `429 Too Many Requests`를 반환한다.
- [ ] 서버 세션의 `email`/`role`과 클라이언트 컨텍스트(`device_type`, `display_mode`, `app_version`, `category`, `path`, `message`, `detail`)를 결합해 기존 시스템 로그 뷰어 필터와 호환되는 구조화 포맷으로 `backups/logs/client-pwa.log`에 스레드 안전하게 기록하며 크기 기반 로테이션(5MB × 5개 백업, Windows 파일 잠금 안전 폴백 포함)을 수행한다.
- [ ] 시스템 로그 조회 API에서 `client-pwa.log` 파일 목록 조회와 `log_type=client` 조회·레벨/키워드 필터링이 정상 동작하며, 시스템 로그 뷰어 UI에서도 해당 로그 파일이 노출·필터링됨을 테스트로 검증한다.
- [ ] `assets.db` SQLite 스키마·세션을 사용하지 않아 DB 경합이나 백업 오염이 발생하지 않음을 확인한다.
