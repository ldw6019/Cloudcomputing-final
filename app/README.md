# app

API와 서비스 코드.

- 진입점(핸들러 또는 웹 앱)
- 입력 검증: 형식, 크기 제한, 거부 시 `error` 응답
- `request_id` 발급 또는 수신, 응답에 `model_version`·`latency_ms` 포함
- 결과·상태 기록 (저장 구조는 [../docs/operations.md](../docs/operations.md))
- 로그 한 줄 형식은 [../docs/operations.md](../docs/operations.md)

요청·응답 계약: [../docs/api-spec.md](../docs/api-spec.md)
