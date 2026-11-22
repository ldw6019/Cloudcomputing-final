# API 명세

구현(`app/`)과 맞춘 계약이다. 코드가 바뀌면 여기를 고친다.

## 인증
모든 요청에 헤더 `x-api-key`가 필요하다. 없거나 틀리면 `403`. 키마다 초당 2회, 하루 200회까지 부를 수 있다.

## POST /extract
공지에서 일정을 추출한다.

| 요청 필드 | 형식 | 필수 | 설명 |
|---|---|---|---|
| `request_id` | 영문·숫자·`-`·`_`, 64자 이하 | 선택 | 없으면 서버가 발급한다. 같은 값으로 다시 보내면 모델을 다시 부르지 않고 저장된 결과를 돌려준다 |
| `input.text` | 문자열, 1,500자 이하 | 필수 | 공지 글 |
| `input.today` | `YYYY-MM-DD` | 필수 | 상대 날짜 계산 기준 |
| `options.max_events` | 1~5, 기본 5 | 선택 | 추출할 일정 최대 개수 |

| 응답 필드 | 설명 |
|---|---|
| `request_id` | 요청 식별자 |
| `prediction.events[]` | `title`, `date`(YYYY-MM-DD), `start`·`end`(HH:MM 또는 null), `place`(또는 null), `evidence`(근거 문장). 실패하면 `prediction`은 null |
| `model_version` | `프롬프트 버전:프롬프트 sha256 앞 12자리:모델 ID` (예: `extract-v1:0a1b2c3d4e5f:claude-opus-5-5`) |
| `latency_ms` | 요청 처리 시간 |
| `error` | 성공하면 null, 실패하면 `type`과 `message` |

처리 순서: 입력 검증 → 개인정보 마스킹(전화·메일·링크·긴 번호) → 모델 호출 → 결과 검사 → 기록.
결과 검사에서 날짜 형식이 틀리거나 `evidence`가 공지에 그대로 있지 않은 일정은 버린다.

## GET /requests/{request_id}
저장된 상태(`RECEIVED`, `SUCCEEDED`, `FAILED`)와 결과를 다시 조회한다. 응답에는 `status`, `prediction`, `model_version`, `latency_ms`, `created_at`, `error`가 들어 있다. 기록은 7일 뒤 삭제된다.

## 오류 코드

| HTTP | `error.type` | 언제 |
|---|---|---|
| 400 | `invalid_input` | JSON이 아님, 빈 공지, 1,500자 초과, `today` 형식 오류, `max_events` 범위 밖. 모델을 부르지 않는다 |
| 403 | | API 키 없음·틀림 (API Gateway가 응답) |
| 404 | `not_found` | 없는 `request_id` 조회 |
| 409 | `in_progress` | 같은 `request_id`를 처리하는 중 |
| 429 | | 사용량 한도 초과 (API Gateway가 응답) |
| 502 | `model_error`, `model_format` | 모델 호출 실패(키 없음 포함), 형식이 맞지 않는 출력 |
| 504 | `timeout` | 모델 응답이 15초를 넘김 |

## 호출 예시
TODO: 배포 후 실제 정상·오류 호출 결과를 붙인다.
