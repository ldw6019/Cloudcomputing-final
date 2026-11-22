# app

Lambda 코드. 요청 하나는 아래 순서로 처리된다.

| 순서 | 하는 일 | 파일 |
|---|---|---|
| 1 | 입력 검증: 틀리면 모델을 부르지 않고 400 | `core.py` `validate` |
| 2 | 개인정보 마스킹: 전화·메일·링크·긴 번호를 가림. 날짜와 시각 표기는 남김 | `core.py` `scrub` |
| 3 | 모델 호출: Claude API, 구조화 출력(JSON) | `llm.py` `call_model` |
| 4 | 결과 검사: 형식 검증(값의 모양) → 의미 검증(근거 문장, 날짜 검산)을 통과한 일정만 남김 | `core.py` `clean_events`, `check_format`, `check_meaning` |
| 5 | 기록과 응답: DynamoDB 저장(요청한 API 키의 ID를 주인으로 남김), 로그 한 줄, `request_id`·`model_version`·`latency_ms` | `handler.py`, `store.py` |

환경변수: `TABLE_NAME`, `MODEL_ID`, `AI_SECRET_NAME`(Claude API 키가 든 비밀값의 ARN. 키 자체가 아니다).

요청·응답 계약: [../docs/api-spec.md](../docs/api-spec.md) · 로그와 저장 항목: [../docs/operations.md](../docs/operations.md)
