# 운영: IAM, 로그, 비용, 자원 정리

템플릿(`infra/template.yaml`)에 적은 값과 계획값이다. 배포 후 실제 값과 캡처(`docs/evidence/`)로 채운다.

## 배포 환경
- AWS 계정 하나, 서울 리전(`ap-northeast-2`), 스택 이름 `coldstart-extract`
- 팀원 두 명이 각자 자기 IAM 사용자로 접속한다. 루트 사용자는 계정 관리(예산 알람, IAM 사용자 생성)에만 쓰고 배포에는 쓰지 않는다.

## IAM
| 주체 | 권한 | 범위 |
|---|---|---|
| 호출자 | API 키 + 사용량 계획 (호출 제한) | 키마다 초당 2회(순간 5회), 하루 200회 |
| 호출자 | 저장된 결과 조회 (접근 범위) | 자기 키로 만든 기록만. Lambda 코드가 기록의 `owner`(API 키 ID)와 비교한다 |
| API Gateway | Lambda 호출 | 이 함수만 |
| Lambda 실행 역할 | `bedrock:InvokeModel` | 추론 프로필 `global.amazon.nova-2-lite-v1:0` 하나와, 그 프로필을 거친 Nova 2 Lite 모델 호출만(2026-12-09부터. 이전은 `apac.amazon.nova-lite-v1:0`). `global` 프로필은 리전 칸이 빈 모델 ARN으로 오므로 모델 ARN의 리전 자리만 `*`다 |
| Lambda 실행 역할 | `dynamodb:PutItem`, `GetItem`, `UpdateItem` | `extract_requests` 테이블만 |
| Lambda 실행 역할 | `s3:PutObject`, `s3:GetObject` | 캘린더 파일 버킷의 `ics/` 아래만. 읽기 권한은 미리 서명된 URL을 만들 때 쓰인다 (2026-12-10부터) |
| 캘린더 파일 버킷 | 퍼블릭 액세스 전부 차단, 기본 암호화(SSE-S3), HTTPS가 아닌 접근 거절 | 사용자는 Lambda가 만든 1시간짜리 미리 서명된 URL로만 파일을 받는다 |
| Lambda 실행 역할 | CloudWatch Logs 쓰기 | 11월 25일 배포는 `AWSLambdaBasicExecutionRole`을 사용했다. 로컬 템플릿은 `logs:CreateLogStream`, `logs:PutLogEvents`를 프로젝트 로그 그룹의 스트림으로 제한한다 |
| 배포 계정에서 발급한 개발자 IAM 사용자 | `AdministratorAccess` | 11월 25일 배포 계정의 운영 기록. 배포 담당자는 스택 리소스의 생성·수정 권한이 필요하고, 조회 담당자는 프로젝트 리소스의 읽기 권한으로 확인할 수 있다 |

IAM 사용자 권한은 배포와 운영 확인에 사용한다. Lambda 실행 역할 권한은 서비스가 요청을 처리할 때 적용한다. API 호출자는 API Gateway 키로 요청한다.

비밀정보: 모델 호출에는 API 키가 없다. Lambda 실행 역할의 IAM 권한으로 Bedrock을 부른다. 남는 비밀값은 API Gateway의 API 키 하나이고, 코드·템플릿·Git에 쓰지 않는다. 액세스 키와 `.env`는 Git에 올리지 않는다.

## 로그와 지표
- Lambda 처리마다 한 줄(JSON): `timestamp`, `request_id`, `method`, `http_status`, `status`, `model_version`, `function_version`, `error_type`, `error_detail`, `latency_ms`, `input_tokens`, `output_tokens`, `dropped_events`, `dropped_reasons`. 공지 내용은 남기지 않는다.
- `dropped_reasons`는 결과 검사에서 버린 일정의 이유별 개수다. `format`은 형식 검증, `evidence`·`date_range`·`date_mismatch`·`weekday`·`relative`는 의미 검증에서 버린 것이다 ([API 명세](api-spec.md)의 "결과 검사").
- 로그 그룹은 템플릿에서 만들고 14일 보관한다. 그룹 이름은 스택의 `LogGroupName`에서 확인한다. `LOOKED_UP`은 GET 조회, `REPLAYED`는 같은 ID의 재시도다. Gateway가 앞에서 차단한 요청은 HTTP 응답과 Gateway 지표에서 확인한다.
- 오류 원인 찾기: 응답의 `request_id`로 로그를 검색하면 그 요청의 `status`와 `error_type`이 나온다. 모델 호출이 실패했으면 `error_detail`에 Bedrock이 준 오류 이름(예: `AccessDeniedException`, `ThrottlingException`)이 있다. 이 값은 응답에는 넣지 않는다.

| 지표 (네임스페이스 `ColdstartExtract`) | 만드는 방법 | 쓰임 |
|---|---|---|
| `success_count` | 로그에서 `status`가 `SUCCEEDED`인 줄을 센다 | 성공한 요청 수 |
| `error_count` | 로그에서 `status`가 `FAILED`인 줄을 센다 (400 포함) | 실패한 요청 수 |
| `latency_ms` | 처음 성공한 POST의 앱 처리 시간만 기록한다 | 정상 추출 지연 추세. 전체 왕복 시간과 함께 3초 목표를 확인한다 |

세 지표는 템플릿의 로그 지표 필터가 만든다. 코드에서 따로 보내지 않는다.

| AI 지표 | 정의 | 값 |
|---|---|---|
| 필드 정확도 | 평가 세트에서 날짜·시작·끝·장소 칸이 정답과 같은 비율 | 64.2% (43/67), 73.1% (49/67). 2026-11-25, `extract-v3`, PC에서 Bedrock을 직접 불러 두 번 실행. 기준 90%에 미달 |
| 상대 날짜 정확도 | 평가 세트 "모호" 유형(내일, 모레, 이번 주·다음 주 X요일, 연도 없는 날짜)의 날짜 칸이 정답과 같은 건수 | 4/5 (2차 실행) |
| 검사에서 버린 일정 | 로그 `dropped_reasons`의 이유별 합계 | TODO: 실제 호출 로그로 집계 |

## 데이터와 개인정보
- S3 캘린더 파일 `ics/{request_id}.ics`: 추출한 일정(제목, 날짜, 시각, 장소, 근거 문장)만 담는다. 7일 뒤 수명 주기 규칙으로 삭제.
- DynamoDB `extract_requests` (PK `request_id`): `status`, 개인정보를 가린 입력, 결과, `model_version`, `latency_ms`, `error_type`, `created_at`, `expires_at`, `owner`(요청한 API 키의 ID. 키 값이 아니다). 7일 뒤 자동 삭제(TTL).
- 수집 목적: 일정 추출과 결과 재조회. 계정이나 사용자 식별 정보는 받지 않는다.
- 모델에 보내기 전과 저장하기 전에 전화번호·메일·링크·긴 번호(7자리 이상, 계좌번호)를 가린다. 가린 글만 모델(Bedrock)에 보낸다. 공지 글은 AWS 밖으로 나가지 않는다. 다만 `global` 추론 프로필을 쓰므로 서울이 아닌 다른 나라의 리전에서 처리될 수 있다(2026-12-09 모델 교체부터. 그 전 `apac` 프로필은 아시아·태평양 안).
- 이메일·링크 전체를 먼저 가린다. 예를 들어 `20261203@example.com`의 숫자는 이메일과 함께 사라진다. 그다음 남은 공지에서 아래 표기를 잠시 빼 두고 전화·번호를 가린 뒤 되돌린다. 로컬 시험(`tests/test_app.py`)에 두 경우를 구별하는 사례가 있다.

| 남기는 표기 | 예 | 조건 |
|---|---|---|
| 8자리 날짜와 그 범위 | `20261203`, `2026.12.03`, `20261203-20261205` | 실제 달력 날짜일 때만. `20261234`는 날짜가 아니므로 가린다 |
| 콜론 없는 시간 범위 | `1500-1700` | 앞뒤가 모두 시각이고 뒤가 더 늦을 때만. `1588-1234`는 전화번호로 보고 가린다 |

- 그 대가로, 우연히 날짜 꼴인 8자리 번호(예: `20201105`)와 시간 범위 꼴인 대표번호(예: `1600-1700`)는 가려지지 않는다.
- 공지에 적힌 이름은 가리지 못한다. 그래서 보관 기간을 7일로 두고 자동 삭제한다. 로그에는 공지 글을 남기지 않는다.

## 비용
| 항목 | 가정 | 월 비용 |
|---|---|---|
| 모델 (Bedrock Nova Lite) | 1,000건, 입력 1,000토큰·출력 300토큰. 100만 토큰당 단가(2026-11-16 확인): 입력 $0.06 / 출력 $0.24 | 약 $0.13 (입력 $0.06 + 출력 $0.07). 실제 토큰 수는 로그의 `input_tokens`, `output_tokens`로 확인한다 |
| 모델 (Bedrock Nova 2 Lite, 2026-12-09부터) | 1,000건. 실측 토큰(평가 세트, `extract-v4`): 입력 약 3,150, 출력 25~181 | 【Nova 2 Lite 단가 확인 후 계산】 |
| Lambda | 호출 1,000건 × 실행시간 × 256MB. 실측: 배포 직후 첫 호출의 실행 3,924ms(과금 4,052ms), 메모리 94MB 사용, 초기화 127ms(2026-11-25). 바로 이어서 부른 호출은 응답의 `latency_ms`가 883ms(2026-11-29) | TODO: 요금표로 계산 |
| API Gateway | 호출 1,000건 (오류 요청 포함) | TODO |
| DynamoDB | 새 요청마다 쓰기 2회, GET·중복 POST는 강한 일관성 읽기. 만료 시점은 생성 후 7일 | TODO |
| CloudWatch | 로그 1,000줄 × 약 0.3KB, 사용자 정의 지표 3개 | TODO |
| S3 (캘린더 파일) | 파일 1,000개 × 약 1KB, 7일 보관, PUT 1,000회·GET 수백 회 | 【요금표로 계산】. 저장량이 1MB 안팎이라 사실상 요청 요금만 든다 |
| 데이터 전송 | 요청·응답이 건당 수 KB | TODO |

모델 비용도 AWS 청구서에 함께 잡힌다. 금액은 배포 후 요금표와 Billing으로 채운다.

보호 장치: AWS Budgets 알람 $5, API 키 사용량 한도(하루 200회).

예산 알림의 콘솔 설정과 시험 지표·비용을 기록하는 순서는 [12~13주차 실습 안내](week12-13-aws.md)에 있다.

실제 청구: 2026-11-29 예산 화면 기준 11월 누적 US$0.01, 월말 예상 US$0.02 (배포 3회, 호출 10여 건, 평가 20건 2회를 포함. 요금은 하루쯤 늦게 반영된다). 서비스별 금액은 청구서 화면으로 확인해 채운다 (TODO).

## 자원 정리
1. 캘린더 파일 버킷을 비운다: `aws s3 rm s3://<IcsBucketName>/ --recursive` (배포 출력의 `IcsBucketName`). 파일이 남은 버킷은 CloudFormation이 지우지 못해 `sam delete`가 실패한다
2. `sam delete`로 스택 전체 삭제 (API, Lambda, 테이블, 로그 그룹, 버킷)
   - 템플릿에서 지울 때 남기는 설정(`Retain`)은 Lambda 버전에만 있다(SAM 기본값). 함수가 지워지면 Lambda가 그 함수의 버전을 모두 같이 지우므로 남지 않는다. 테이블·로그 그룹·버킷은 `DeletionPolicy: Delete`
   - 아직 실행하지 않았다. 발표 뒤 자원 정리 때 실행하고 결과를 적는다
   - 배포할 때 SAM이 코드 묶음을 올리는 S3 버킷(`aws-sam-cli-managed-default-...`)은 이 스택에 들어 있지 않다. 따로 남는지는 삭제해 본 뒤 확인해서 적는다 (TODO)
3. 콘솔에서 남은 자원이 없는지 확인
4. Invoke URL이 응답하지 않는지 확인
