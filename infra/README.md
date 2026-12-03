# infra

경로 C (API Gateway + Lambda). `template.yaml` 하나로 전부 만들고 지운다.

## 템플릿이 만드는 것
| 자원 | 설정 |
|---|---|
| API Gateway (REST) | 스테이지 `prod`, 모든 요청에 API 키 필요, 사용량 계획(초당 2회, 하루 200회) |
| Lambda | Python 3.14, 256MB, 20초, 코드 `../app/`. 실행 역할은 테이블 하나와 Bedrock 추론 프로필 하나만 쓸 수 있다 |
| DynamoDB | `extract_requests`, 요청당 과금, TTL 속성 `expires_at` |
| CloudWatch Logs | Lambda 로그 그룹, 14일 보관 |

| 로그 지표 필터 3개 | `success_count`, `error_count`, `latency_ms` (네임스페이스 `ColdstartExtract`) |

파라미터: `ModelId`(기본 `apac.amazon.nova-lite-v1:0`), `DailyQuota`(기본 200).

외부 의존성: Lambda가 Amazon Bedrock(Converse API)을 부른다. 15초 안에 답이 없으면 504, 호출이 실패하면 502로 답한다. 추가로 설치하는 패키지는 없다(boto3는 Lambda 런타임에 있다).
배포할 때마다 번호가 붙은 Lambda 버전이 만들어지고(`live` 별칭), 그 번호가 요청 로그의 `function_version`에 남는다.

## 배포 순서
1. `cd infra`
2. `sam build`
3. `sam deploy` (기본값은 `samconfig.toml`: 스택 `coldstart-extract`, 리전 `ap-northeast-2`)
4. 출력의 `ApiUrl`로 호출해 본다 (API 키 값은 콘솔 API Gateway의 "API 키"에서 본다)

배포 전에 콘솔의 Bedrock 플레이그라운드에서 Amazon Nova Lite를 한 번 불러, 계정에서 모델을 쓸 수 있는지 확인한다.

외부 서비스 실패를 일부러 만들 때: `sam deploy --parameter-overrides ModelId=apac.amazon.nova-lite-v9:9`처럼 없는 모델 ID로 배포하고 호출하면 502가 나온다. 확인한 뒤 `sam deploy --parameter-overrides ModelId=apac.amazon.nova-lite-v1:0`으로 되돌린다.

다른 모델로 바꿀 때는 `ModelId`와 함께 템플릿의 `foundation-model/...` 줄도 바꾼다.

## 배포 기록 (버전 연결용)
배포할 때마다 한 줄 적는다. 코드(Git 커밋), 배포(Lambda 버전), 모델(`model_version`), 평가 세트 버전이 이 표에서 이어진다.

| 날짜 | Git 커밋 | Lambda 버전 | `model_version` | 평가 세트 |
|---|---|---|---|---|
| 2026-11-25 15:31 | `ec4be93` (+ 설정 파일 주석을 영어로 바꾼 것, 커밋 전) | 1 | `extract-v1:a396fc597595:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건에서 상대 날짜 오류를 확인해 `extract-v2`로 고침 |
| 2026-11-25 15:44 | 커밋 전 작업본 (`extract-v2`) | 2 | `extract-v2:3af086f12082:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건에서 날짜는 맞고 시작 시각이 빠져 `extract-v3`로 고침 |
| 2026-11-25 15:51 | `6b8cecc` (`extract-v3`) | 3 | `extract-v3:e51d2b82bc89:apac.amazon.nova-lite-v1:0` | 아직 돌리지 않음 (`eval-v1`) |
| 2026-11-29 저녁 | 커밋 전 작업본 (`extract-v4`) | 4 | `extract-v4:e15f8df119dd:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건이 502(`ModelErrorException`) |
| 2026-11-29 저녁 | 커밋 전 작업본 (`extract-v3`으로 되돌림) | 5 (2026-11-30 로그의 `function_version`으로 확인) | `extract-v3:e51d2b82bc89:apac.amazon.nova-lite-v1:0` | 돌리지 않음. 실제 호출 1건 정상(200, 3,880ms) |

| 항목 | 값 |
|---|---|
| 리전 | `ap-northeast-2` |
| Invoke URL | `https://1sfq6u79nf.execute-api.ap-northeast-2.amazonaws.com/prod` (스택을 지웠다 다시 만들면 바뀐다. API 키가 있어야 호출된다) |
| 실행 역할 ARN | TODO: 배포 후 (계정 ID는 가린다) |

삭제 순서는 [../docs/operations.md](../docs/operations.md)에 있다.
