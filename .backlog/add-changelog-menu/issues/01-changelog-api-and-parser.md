# 01 — 백엔드 Changelog 파서 및 조회 API 구현

**Spec:** [spec.md](../spec.md)

**What to build:** 루트 `CHANGELOG.md`를 Keep a Changelog 규격으로 파싱(내부 `.backlog/...` 상대 링크 제거, `mtime` 기반 인메모리 캐싱, 파일 누락 시 빈 목록 폴백)하여 구조화된 JSON으로 반환하는 `GET /api/changelog` 엔드포인트를 구현하고, `admin`·`viewer` 허용 및 미인증 `401` 경계를 검증하는 백엔드 테스트를 작성한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] `GET /api/changelog` 호출 시 로그인된 `admin` 및 `viewer` 사용자는 `200 OK`와 `{ current_version, releases }` 스키마 응답을 받고, 미인증 요청은 `401 Unauthorized`로 차단된다.
- [ ] `Added`, `Changed`, `Fixed`, `Improved`, `Removed` 5개 섹션 타입과 상위 항목 제목·하위 상세 불릿 계층 구조가 정확히 파싱되며, 첫 번째 릴리즈에 `is_latest: true`가 설정된다.
- [ ] 항목 내 `([상세 스펙](.backlog/...))` 등 내부 상대 경로 마크다운 링크가 응답 문자열에서 제거된다.
- [ ] `CHANGELOG.md` 파일의 `mtime`이 변경되면 캐시가 무효화되어 최신 내용이 반영되며, 파일이 없거나 비어 있는 경우 500 오류 없이 `releases: []`를 안전하게 반환한다.
- [ ] 백엔드 테스트(`FastAPI TestClient` + 임시 `CHANGELOG.md` 격리 심)가 모두 통과한다.
