# infra

경로 C (API Gateway + Lambda). `template.yaml` 하나로 전부 만들고 지운다.

## 템플릿이 만드는 것
| 자원 | 설정 |
|---|---|
| API Gateway (REST) | 스테이지 `prod`, 모든 요청에 API 키 필요, 사용량 계획(초당 2회, 하루 200회) |
| Lambda | Python 3.14, 256MB, 20초, 코드 `../app/` |
| DynamoDB | `extract_requests`, 요청당 과금, TTL 속성 `expires_at` |
| Secrets Manager | 빈 비밀값 (Claude API 키는 배포 후 콘솔에서 넣는다) |
| CloudWatch Logs | Lambda 로그 그룹, 14일 보관 |

| 로그 지표 필터 3개 | `success_count`, `error_count`, `latency_ms` (네임스페이스 `ColdstartExtract`) |

파라미터: `ModelId`(기본 `claude-opus-5-5`), `DailyQuota`(기본 200).

외부 의존성: Lambda가 AWS 밖의 Claude API를 부른다. 15초 안에 답이 없으면 504, 호출이 실패하면 502로 답한다.
배포할 때마다 번호가 붙은 Lambda 버전이 만들어지고(`live` 별칭), 그 번호가 요청 로그의 `function_version`에 남는다.

## 배포 순서
1. `cd infra`
2. `sam build`
3. `sam deploy` (기본값은 `samconfig.toml`: 스택 `coldstart-extract`, 리전 `ap-northeast-2`)
4. 출력의 `SecretArn` 비밀값에 Claude API 키를 넣는다
5. 출력의 `ApiUrl`로 호출해 본다

모델을 바꿀 때: `sam deploy --parameter-overrides ModelId=claude-haiku-5-5`

## 배포 기록 (버전 연결용)
배포할 때마다 한 줄 적는다. 코드(Git 커밋), 배포(Lambda 버전), 모델(`model_version`), 평가 세트 버전이 이 표에서 이어진다.

| 날짜 | Git 커밋 | Lambda 버전 | `model_version` | 평가 세트 |
|---|---|---|---|---|
| TODO: 첫 배포 후 | | | | `eval-v1` |

| 항목 | 값 |
|---|---|
| 리전 | `ap-northeast-2` |
| Invoke URL | TODO: 배포 후 |
| 실행 역할 ARN | TODO: 배포 후 (계정 ID는 가린다) |

삭제 순서는 [../docs/operations.md](../docs/operations.md)에 있다.
