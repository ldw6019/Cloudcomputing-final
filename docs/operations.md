# 운영: IAM, 로그, 비용, 자원 정리

템플릿(`infra/template.yaml`)에 적은 값과 계획값이다. 배포 후 실제 값과 캡처(`docs/evidence/`)로 채운다.

## 배포 환경
- AWS 계정 하나, 서울 리전(`ap-northeast-2`), 스택 이름 `coldstart-extract`
- 팀원은 IAM 사용자로 접속한다. 읽기 권한만 주고, Claude API 키 비밀값의 `secretsmanager:GetSecretValue`는 거부한다.

## IAM
| 주체 | 권한 | 범위 |
|---|---|---|
| 호출자 | API 키 + 사용량 계획 (호출 제한) | 키마다 초당 2회(순간 5회), 하루 200회 |
| 호출자 | 저장된 결과 조회 (접근 범위) | 자기 키로 만든 기록만. Lambda 코드가 기록의 `owner`(API 키 ID)와 비교한다 |
| API Gateway | Lambda 호출 | 이 함수만 |
| Lambda 실행 역할 | `secretsmanager:GetSecretValue` | Claude API 키가 든 비밀값 하나만 |
| Lambda 실행 역할 | `dynamodb:PutItem`, `GetItem`, `UpdateItem` | `extract_requests` 테이블만 |
| Lambda 실행 역할 | CloudWatch Logs 쓰기 | AWS 관리형 정책 `AWSLambdaBasicExecutionRole` |
| 팀원 IAM 사용자 | 읽기 | 비밀값 읽기는 거부 |

비밀정보: Claude API 키는 Secrets Manager에 두고 Lambda가 실행할 때 읽는다. 코드, 환경변수, 템플릿, Git에 키를 쓰지 않는다 (환경변수 `AI_SECRET_NAME`에는 비밀값의 ARN만 있다). 템플릿은 빈 비밀값만 만들고, 값은 배포 후 콘솔에서 넣는다. 키는 이 프로젝트 전용으로 만들어 지출 한도를 걸고, 발표 뒤 폐기한다. 액세스 키와 `.env`는 Git에 올리지 않는다.

## 로그와 지표
- 요청마다 한 줄(JSON): `timestamp`, `request_id`, `status`, `model_version`, `function_version`, `error_type`, `latency_ms`, `input_tokens`, `output_tokens`, `dropped_events`, `dropped_reasons`. 공지 내용은 남기지 않는다.
- `dropped_reasons`는 결과 검사에서 버린 일정의 이유별 개수다. `format`은 형식 검증, `evidence`·`date_range`·`date_mismatch`·`weekday`·`relative`는 의미 검증에서 버린 것이다 ([API 명세](api-spec.md)의 "결과 검사").
- 로그 그룹은 템플릿에서 만들고 14일 보관한다.
- 오류 원인 찾기: 응답의 `request_id`로 로그를 검색하면 그 요청의 `status`와 `error_type`이 나온다.

| 지표 (네임스페이스 `ColdstartExtract`) | 만드는 방법 | 쓰임 |
|---|---|---|
| `success_count` | 로그에서 `status`가 `SUCCEEDED`인 줄을 센다 | 성공한 요청 수 |
| `error_count` | 로그에서 `status`가 `FAILED`인 줄을 센다 (400 포함) | 실패한 요청 수 |
| `latency_ms` | 로그의 `latency_ms` 값을 그대로 지표로 쓴다 | 평균 응답 시간 (기준 3초 이하) |

세 지표는 템플릿의 로그 지표 필터가 만든다. 코드에서 따로 보내지 않는다.

| AI 지표 | 정의 | 값 |
|---|---|---|
| 필드 정확도 | 평가 세트에서 날짜·시작·끝·장소 칸이 정답과 같은 비율 | TODO: 실제 모델로 측정 |
| 상대 날짜 정확도 | 평가 세트 "모호" 유형(내일, 모레, 이번 주·다음 주 X요일, 연도 없는 날짜)의 날짜 칸이 정답과 같은 건수 | TODO: 실제 모델로 측정 |
| 검사에서 버린 일정 | 로그 `dropped_reasons`의 이유별 합계 | TODO: 실제 호출 로그로 집계 |

## 데이터와 개인정보
- DynamoDB `extract_requests` (PK `request_id`): `status`, 개인정보를 가린 입력, 결과, `model_version`, `latency_ms`, `error_type`, `created_at`, `expires_at`, `owner`(요청한 API 키의 ID. 키 값이 아니다). 7일 뒤 자동 삭제(TTL).
- 수집 목적: 일정 추출과 결과 재조회. 계정이나 사용자 식별 정보는 받지 않는다.
- 모델에 보내기 전과 저장하기 전에 전화번호·메일·링크·긴 번호(7자리 이상, 계좌번호)를 가린다. 가린 글만 AWS 밖의 모델 API로 나간다.
- 번호를 가리는 규칙이 날짜와 시각을 지우지 않도록, 가리기 전에 아래 표기를 먼저 빼 두었다가 되돌린다. 로컬 시험(`tests/test_app.py`)에 표기별 시험이 있다.

| 남기는 표기 | 예 | 조건 |
|---|---|---|
| 8자리 날짜와 그 범위 | `20261203`, `2026.12.03`, `20261203-20261205` | 실제 달력 날짜일 때만. `20261234`는 날짜가 아니므로 가린다 |
| 콜론 없는 시간 범위 | `1500-1700` | 앞뒤가 모두 시각이고 뒤가 더 늦을 때만. `1588-1234`는 전화번호로 보고 가린다 |

- 그 대가로, 우연히 날짜 꼴인 8자리 번호(예: `20201105`)와 시간 범위 꼴인 대표번호(예: `1600-1700`)는 가려지지 않는다.
- 공지에 적힌 이름은 가리지 못한다. 그래서 보관 기간을 7일로 두고 자동 삭제한다. 로그에는 공지 글을 남기지 않는다.

## 비용
| 항목 | 가정 | 월 비용 |
|---|---|---|
| 모델 (Claude API) | 1,000건, 입력 1,000토큰·출력 300토큰. 100만 토큰당 단가(2026-11-03 기준): Haiku 5.5 입력 $0.10 / 출력 $0.50, Opus 5.5 입력 $4 / 출력 $20 | Haiku 5.5 약 $0.25, Opus 5.5 약 $10 【모델 선택 후 확정】 |
| Lambda | 호출 1,000건 × 실행시간 【측정값】초 × 256MB | TODO: 요금표와 측정값으로 계산 |
| API Gateway | 호출 1,000건 (오류 요청 포함) | TODO |
| DynamoDB | 쓰기 2,000회(요청마다 기록 1회, 갱신 1회), 저장량 1,000건 × 약 2KB, 7일 뒤 삭제 | TODO |
| CloudWatch | 로그 1,000줄 × 약 0.3KB, 사용자 정의 지표 3개 | TODO |
| Secrets Manager | 비밀값 1개, 읽기 호출은 Lambda가 새로 뜰 때만 | TODO |
| 데이터 전송 | 요청·응답이 건당 수 KB, 모델 API로 나가는 글도 건당 수 KB | TODO |

모델 비용은 AWS 청구서가 아니라 Claude Console에 따로 잡힌다. AWS 쪽 금액은 배포 후 요금표와 Billing으로 채운다.

보호 장치: AWS Budgets 알람 $5, API 키 사용량 한도, Claude Console 지출 한도.

## 자원 정리
1. `sam delete`로 스택 전체 삭제 (API, Lambda, 테이블, 비밀값, 로그 그룹)
2. 콘솔에서 남은 자원이 없는지 확인
3. Invoke URL이 응답하지 않는지 확인
4. Claude API 키 폐기
