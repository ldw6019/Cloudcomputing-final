# API 명세

계획 단계의 계약이다. 구현하면서 바뀌면 여기를 고친다.

## 인증
모든 요청에 헤더 `x-api-key`가 필요하다. 없거나 틀리면 `403`.

## POST /extract
공지에서 일정을 추출한다.

| 요청 필드 | 형식 | 필수 | 설명 |
|---|---|---|---|
| `request_id` | 문자열 | 선택 | 없으면 서버가 발급. 같은 값으로 다시 보내면 한 번만 기록 |
| `input.text` | 문자열, 1,500자 이하 | 필수 | 공지 글 |
| `input.today` | `YYYY-MM-DD` | 필수 | 상대 날짜 계산 기준 |
| `options.max_events` | 1~5, 기본 5 | 선택 | 추출할 일정 최대 개수 |

| 응답 필드 | 설명 |
|---|---|
| `request_id` | 요청 식별자 |
| `prediction.events[]` | `title`, `date`(YYYY-MM-DD), `start`·`end`(HH:MM 또는 null), `place`, `evidence`(근거 문장) |
| `model_version` | 프롬프트 버전 + 프롬프트 sha256 앞 12자리 + 모델 ID |
| `latency_ms` | 요청 처리 시간 |
| `error` | 실패 시 `type`, `message` |

## GET /requests/{request_id}
저장된 상태(RECEIVED, SUCCEEDED, FAILED)와 결과를 다시 조회한다. 7일 뒤 삭제된다.

## 오류 코드

| HTTP | `error.type` | 언제 |
|---|---|---|
| 400 | `invalid_input` | 빈 공지, 1,500자 초과, `today` 형식 오류 |
| 403 | | API 키 없음·틀림 (API Gateway가 응답) |
| 404 | `not_found` | 없는 `request_id` 조회 |
| 429 | | 사용량 한도 초과 (API Gateway가 응답) |
| 502 | `model_error`, `model_format` | 모델 호출 실패, 형식이 맞지 않는 출력 |
| 504 | `timeout` | 모델 응답 시간 초과 |

## 호출 예시
TODO: 배포 후 실제 정상·오류 호출 결과를 붙인다.
