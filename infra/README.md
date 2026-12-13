# infra

경로 C (API Gateway + Lambda). `template.yaml` 하나로 전부 만들고 지운다.

## 템플릿이 만드는 것
| 자원 | 설정 |
|---|---|
| API Gateway (REST) | 스테이지 `prod`, 사용량 계획(초당 2회, 하루 200회). 화면 `GET /`만 키 없이, 나머지는 API 키 필요 |
| Lambda | Python 3.14, 256MB, 20초, 코드 `../app/`. 실행 역할은 테이블 하나, Bedrock 추론 프로필 하나, 캘린더 버킷의 `ics/` 아래만 쓸 수 있다 |
| S3 (캘린더 파일) | 비공개 버킷(퍼블릭 액세스 차단, SSE-S3, HTTPS만), `ics/` 아래 7일 뒤 삭제. `sam delete` 전에 비워야 한다 |
| DynamoDB | `extract_requests`, 요청당 과금, TTL 속성 `expires_at` |
| CloudWatch Logs | `/coldstart/<스택 이름>/extract`, 14일 보관. Lambda 역할은 이 로그 그룹의 스트림에만 쓴다 |
| 로그 지표 필터 3개 | `success_count`, `error_count`, `latency_ms` (네임스페이스 `ColdstartExtract`) |

파라미터: `DailyQuota`(기본 200). 모델 ID(`global.amazon.nova-2-lite-v1:0`)는 파라미터가 아니라 템플릿에 글자로 적는다. 2026-12-09 파라미터로 두었을 때 값만 바꾼 배포에서 새 Lambda 버전이 나오지 않아 옛 모델로 호출하다 502(`error_detail` `AccessDeniedException`)로 실패했다.

모델 호출: Lambda가 Amazon Bedrock(Converse API)을 부른다. SDK 연결·읽기 시간 초과는 504, 모델 호출 실패는 502로 답한다. 추가로 설치하는 패키지는 없다(boto3는 Lambda 런타임에 있다).
배포할 때마다 번호가 붙은 Lambda 버전이 만들어지고(`live` 별칭), 그 번호가 요청 로그의 `function_version`에 남는다.

## 배포 순서
1. `cd infra`
2. `sam build`
3. `sam deploy` (기본값은 `samconfig.toml`: 스택 `coldstart-extract`, 리전 `ap-northeast-2`)
4. 출력의 `ApiUrl`로 호출해 본다 (API 키 값은 콘솔 API Gateway의 "API 키"에서 본다)

배포 전에 계정에서 모델을 쓸 수 있는지 한 번 불러 본다: `aws bedrock-runtime converse --region ap-northeast-2 --model-id global.amazon.nova-2-lite-v1:0 --messages 'role=user,content=[{text=hello}]'`

배포 출력의 `LogGroupName`으로 로그를 찾고, `FunctionVersionArn` 끝 번호를 로그의 `function_version`과 대조한다. 모델 실패·시간 초과 응답은 로컬 모의 시험으로 재현할 수 있다.

다른 모델로 바꿀 때는 템플릿의 `MODEL_ID` 값과 실행 역할의 `inference-profile/...`, `foundation-model/...` 줄을 같이 바꾼다.

## 배포 기록 (버전 연결용)
배포할 때마다 한 줄 적는다. 코드(Git 커밋), 배포(Lambda 버전), 모델(`model_version`), 평가 세트 버전이 이 표에서 이어진다.

| 날짜 | Git 커밋 | Lambda 버전 | `model_version` | 평가 세트 |
|---|---|---|---|---|
| 2026-11-25 15:31 | `ec4be93` (+ 설정 파일 주석을 영어로 바꾼 것, 커밋 전) | 1 | `extract-v1:a396fc597595:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건에서 상대 날짜 오류를 확인해 `extract-v2`로 고침 |
| 2026-11-25 15:44 | 커밋 전 작업본 (`extract-v2`) | 2 | `extract-v2:3af086f12082:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건에서 날짜는 맞고 시작 시각이 빠져 `extract-v3`로 고침 |
| 2026-11-25 15:51 | `6b8cecc` (`extract-v3`) | 3 | `extract-v3:e51d2b82bc89:apac.amazon.nova-lite-v1:0` | 아직 돌리지 않음 (`eval-v1`) |
| 2026-11-29 저녁 | 커밋 전 작업본 (`extract-v4`) | 4 | `extract-v4:e15f8df119dd:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건이 502(`ModelErrorException`) |
| 2026-11-29 저녁 | 커밋 전 작업본 (`extract-v3`으로 되돌림) | 5 (2026-11-30 로그의 `function_version`으로 확인) | `extract-v3:e51d2b82bc89:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건 정상(200, 3,880ms) |
| 2026-12-09 19:33 | `64bd6ac` (PR #1 머지본) | 6 | `extract-v3:e51d2b82bc89:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 머지 코드 배포 확인 |
| 2026-12-09 20:01 | 모델 교체 작업 중 배포 | 7 | 환경변수 `MODEL_ID`는 아직 Nova Lite | 돌리지 않음. 모델 ID를 템플릿 파라미터로만 바꾸면 새 버전이 안 나오는 문제를 확인함 |
| 2026-12-09 20:04 | `2206eec` 작업본 | 8 | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | `eval-v1` 두 번 100% |
| 2026-12-09 20:54 | `1955f78` 작업본 (사용자 화면) | 9 | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | 프롬프트·모델 같음 |
| 2026-12-10 22:41 | `be667f2` (S3 캘린더 파일) | 10 | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | 프롬프트·모델 같음. `eval-v2`는 2026-12-11 PC에서 두 번 95.1% |
| 2026-12-10 23:11 | `b326d4b` (날짜 없는 공지 검사) | 11 | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | 프롬프트·모델 같음 |
| 2026-12-10 23:17 | `632b481` (요청 목록) | 12 | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | 프롬프트·모델 같음 |
| 2026-12-11 14:18 | `4d0642e` (이우빈 PC에서 배포, 다른 환경 재현) | 13 (지금 `live`) | `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0` | 프롬프트·모델 같음 |

| 항목 | 값 |
|---|---|
| 리전 | `ap-northeast-2` |
| Invoke URL | `https://1sfq6u79nf.execute-api.ap-northeast-2.amazonaws.com/prod` (스택을 지웠다 다시 만들면 바뀐다. API 키가 있어야 호출된다) |
| 실행 역할 ARN | `arn:aws:iam::<계정 ID>:role/coldstart-extract-ExtractExecutionRole-ikUHFOynu0kD` |

콘솔에서 각 리소스를 확인하는 순서는 [12~13주차 실습 안내](../docs/week12-13-aws.md), 삭제 순서는 [운영 문서](../docs/operations.md)에 있다.
