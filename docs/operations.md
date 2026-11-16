# 운영: IAM, 로그, 비용, 자원 정리

계획값이다. 배포 후 실제 값과 캡처(`docs/evidence/`)로 채운다.

## IAM
| 주체 | 권한 | 범위 |
|---|---|---|
| 호출자 | API 키 + 사용량 계획 | 키별 초당·일일 호출 한도 |
| API Gateway | Lambda 호출 | 이 함수만 |
| Lambda 실행 역할 | `bedrock:InvokeModel` | Nova Lite 추론 프로파일과 기반 모델 ARN만 |
| Lambda 실행 역할 | `dynamodb:PutItem`, `GetItem`, `UpdateItem` | `extract_requests` 테이블만 |
| Lambda 실행 역할 | CloudWatch Logs 쓰기 | 이 함수의 로그 그룹만 |

비밀정보: Bedrock은 IAM 역할로 호출해 보관할 키가 없다. 액세스 키와 `.env`는 Git에 올리지 않는다.

## 로그와 지표
- 요청마다 한 줄: `timestamp`, `request_id`, `status`, `model_version`, `error_type`, `latency_ms`, 토큰 수. 공지 내용은 남기지 않는다.
- 호출 수·오류 수·실행 시간은 Lambda와 API Gateway 기본 지표로 본다.

## 데이터와 개인정보
- DynamoDB `extract_requests` (PK `request_id`): 상태, 개인정보를 지운 입력, 결과, `model_version`, `latency_ms`. 7일 뒤 자동 삭제(TTL).
- 저장 전에 전화번호·메일·링크·7자리 이상 숫자를 지운다. 이름·학번은 받지 않는다.

## 비용
| 항목 | 가정 | 월 비용 |
|---|---|---|
| 모델 (Nova Lite) | 1,000건, 입력 1,000토큰·출력 300토큰. 단가 입력 $0.06 / 출력 $0.24 (100만 토큰당) | 약 $0.13 |
| Lambda, API Gateway, DynamoDB, 로그 | 1,000건 | TODO: 실측 |

보호 장치: AWS Budgets 알람 $5, API 키 사용량 한도.

## 자원 정리
1. `sam delete`로 스택 전체 삭제
2. 로그 그룹이 남았는지 확인
3. API 키 폐기, Invoke URL이 응답하지 않는지 확인
