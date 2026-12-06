# 12~13주차 AWS 실습과 통합 시험

**대상** 이우빈 · 클라우드 및 데이터 담당  
**목표** 가상 공지 한 건의 POST 응답, GET 재조회, DynamoDB 항목, CloudWatch 기록을 같은 `request_id`로 확인합니다. 이어서 400과 403, 비용과 권한을 점검합니다.

## 1. 12주차 마무리 · 팀 계정과 Bedrock 확인

### 팀원과 먼저 맞출 것

- 어느 AWS 계정과 프로필을 사용할지, 누가 스택을 배포할지, 기존 서비스 주소가 있는지 확인합니다. 기본값은 **서울(`ap-northeast-2`)**, **`coldstart-extract`**입니다.
- 이미 팀 스택이 있다면 배포 담당자가 이번 변경을 적용할지 먼저 맞춥니다. 관찰만 맡는 팀원은 기존 스택의 CloudFormation, Lambda, DynamoDB, CloudWatch, API Gateway 조회 권한과 팀 테스트 키가 필요합니다.
- AWS 콘솔과 CLI의 로그인 주체, Lambda 실행 역할, API Gateway 테스트 키는 서로 다릅니다. 테스트 키는 호출에만 씁니다. Bedrock은 Lambda 역할로 호출합니다.

### 콘솔에서 Nova Lite 한 번 확인

1. AWS 콘솔 우측 상단에서 팀 계정과 리전 **Asia Pacific (Seoul)**을 확인합니다.
2. 검색창에서 **Amazon Bedrock**을 열고 **Model catalog**에서 **Amazon Nova Lite**를 찾습니다. 모델 상세 또는 **Chat / Text playground**에서 Nova Lite를 선택합니다.
3. APAC 교차 리전 추론 프로필을 선택할 수 있으면 **`apac.amazon.nova-lite-v1:0`**을 선택합니다. 같은 프로필 ID를 직접 확인하려면 아래 AWS CLI 명령을 사용할 수 있습니다.
4. 가상 텍스트 **“테스트입니다. OK 한 단어를 출력해 주세요.”**를 한 번 보내 응답을 확인합니다. 이 확인은 실제 모델 호출이므로 요금이 발생할 수 있습니다. 콘솔 사용자의 성공은 배포된 Lambda 역할의 성공과 별개의 증거입니다.
5. 권한 오류가 나면 계정·소스 리전·프로필 ID·에러 코드를 기록합니다. 콘솔 조회만 제한된 경우 배포 담당자에게 확인을 넘깁니다. APAC 프로필의 목적지 리전에 조직 정책으로 금지된 리전이 있는지도 확인합니다.

```powershell
aws sts get-caller-identity --region ap-northeast-2
aws bedrock get-inference-profile --region ap-northeast-2 --inference-profile-identifier apac.amazon.nova-lite-v1:0 --query "{Id:inferenceProfileId,Status:status}" --output table
```

12주차 워크북의 모델 ID·리전·IAM 점검을 그대로 사용하는 부분입니다. [Bedrock 모델 접근](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html) · [추론 프로필 권한](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-prereq.html)

## 2. 13주차 · 배포 또는 기존 스택 확인

### 배포 담당자가 PowerShell에서 할 일

1. `Cloudcomputing-final` 폴더에서 PowerShell 7을 엽니다. `aws --version`, `sam --version`, `python --version`을 확인합니다. SAM CLI를 찾지 못하면 공식 Windows 설치 안내를 참고한 뒤 터미널을 다시 엽니다. AWS CLI의 계정이 팀 계정인지 `aws sts get-caller-identity --region ap-northeast-2`로 확인합니다. 팀이 별도 프로필을 지정했으면 같은 프로필을 AWS CLI와 SAM에 사용합니다. [SAM CLI 설치](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
2. AWS 콘솔의 **CloudFormation → Stacks**에서 `coldstart-extract`를 찾습니다. 스택이 없다면 **DynamoDB → Tables**에서 `extract_requests`가 다른 스택이나 실습에서 이미 사용 중인지 확인합니다. 이름이 겹치면 기존 자원의 소유자부터 확인합니다.
3. 아래 명령을 순서대로 실행합니다. 린트 또는 빌드에서 멈추면 먼저 그 오류를 해결합니다. 로컬에서 SAM이 Python 3.14를 찾지 못하는 경우 Docker Desktop을 켜고 빌드 명령만 `sam build --use-container`로 바꿀 수 있습니다.

   ```powershell
   Set-Location infra
   sam validate --lint
   if ($LASTEXITCODE -ne 0) { throw '템플릿 검사 실패' }
   sam build
   if ($LASTEXITCODE -ne 0) { throw 'SAM 빌드 실패' }
   sam deploy
   ```

4. 변경 세트의 계정·리전·스택과 예상 리소스(API, Lambda, DynamoDB, IAM 역할, 로그 그룹 및 필터)를 확인한 뒤 배포를 승인합니다. 테이블 삭제·교체가 표시되면 먼저 그 이유를 확인합니다. 기존 버전에서 업데이트할 때 이전 로그 그룹이 교체될 수 있으니, 필요한 로그는 변경 세트를 승인하기 전에 보관합니다.
5. **CloudFormation → 스택 → Events**에서 `CREATE_COMPLETE` 또는 `UPDATE_COMPLETE`를 확인합니다. 실패하면 처음 나타난 `*_FAILED` 행의 리소스 이름과 이유를 확인합니다. 권한 오류라면 배포 주체·Action·Resource를 기록해 권한 담당자에게 전달합니다.

### 콘솔 Outputs에서 가져올 값

AWS 콘솔 **CloudFormation → Stacks → coldstart-extract → Outputs**를 엽니다. 기존 팀 스택을 이용한다면 배포 담당자가 이번 변경을 적용했는지 확인한 뒤 이 단계부터 진행합니다.

| 출력 | 사용할 곳 |
|---|---|
| `ApiUrl` | 호출용 주소. 이미 `/prod`가 포함되어 있으므로 경로를 한 번만 붙입니다. |
| `ApiKeyId` | API Gateway **API keys**에서 찾을 식별자입니다. 키 **값**은 키 상세 화면에서 확인합니다. |
| `TableName` | DynamoDB의 항목 탐색에 씁니다. |
| `FunctionName`, `FunctionVersionArn` | Lambda 상세와 실제 발행된 버전을 확인합니다. 버전 ARN의 끝 번호를 기록합니다. |
| `LogGroupName` | Logs Insights에서 선택할 그룹입니다. 보통 `/coldstart/coldstart-extract/extract`입니다. |

API Gateway 콘솔에서 바로 아래를 확인합니다.

1. **API Gateway → API keys**에서 `ApiKeyId`에 해당하는 키를 엽니다. **Show**로 값만 확인하고, 캡처나 Git에는 그 값을 포함하지 않습니다. 키 조회 권한이 없으면 팀의 배포 담당자가 관리하는 시험용 키를 사용합니다.
2. **Usage plans**에서 해당 키가 연결된 계획을 열고, **Associated API stages**에 이 REST API의 `prod`가 있는지 확인합니다. 템플릿의 기본값은 초당 2회, 버스트 5회, 하루 200회입니다.
3. **IAM → Roles** 또는 **Lambda → 함수 → Configuration → Permissions → Execution role**에서 실행 역할을 확인합니다. 역할 정책에 대상 DynamoDB 테이블, Nova Lite 프로필, 프로젝트 로그 스트림만 표시되는지 봅니다. 로그 그룹은 SAM이 만들며 Lambda는 그 그룹의 스트림에 로그를 씁니다.

## 3. 통합 시험 · 한 번 실행하고 같은 ID 찾기

### 배포 전 확인할 수 있는 로컬 시험

pytest와 boto3가 설치된 Python 환경에서 레포 루트를 열고 아래 명령을 실행합니다. 앱의 Lambda 핸들러, 메모리 저장소, 모의 Bedrock 응답을 사용합니다.

```powershell
python -m pytest tests -q
```

새 시험은 잘못된 Base64 입력의 400, 키 ID 없이 도달한 Gateway 요청의 403, 다른 키의 GET 404가 응답과 로그 양쪽에 기록되는지를 확인합니다.

### 기본 시험

`Cloudcomputing-final` **루트의 PowerShell 7.2 이상**에서 실행합니다. 스크립트는 합성 공지를 사용하고 URL과 키를 실행 중에 묻습니다. 최초 POST는 실제 Bedrock을 한 번 호출하고, 같은 ID 재시도는 기존 결과를 반환하는지 확인합니다.

```powershell
$evidenceFile = "docs/evidence/$(Get-Date -Format yyyyMMdd-HHmmss)-week13-smoke.json"
.\tests\week13-smoke.ps1 -OutFile $evidenceFile
```

스크립트 실행 정책으로 막힌 경우 현재 세션에서만 `Set-ExecutionPolicy -Scope Process RemoteSigned`를 적용한 뒤 다시 실행합니다. 학교에서 관리하는 정책이 적용되는 환경이면 허용된 터미널에서 실행하거나 팀원이 실행할 수 있습니다.

| 시험 이름 | 기대 결과 | 무엇을 보면 되나 |
|---|---|---|
| `extract` | 200 | 가상 공지의 기준일은 고정합니다. 일정 `2026-11-24`, `15:00`, `공학관 401호`와 Nova Lite 모델 버전을 확인합니다. |
| `same-key-lookup` | 200 | 같은 ID의 저장 상태 `SUCCEEDED`와 일정이 POST와 같아야 합니다. |
| `same-id-replay` | 200 | 같은 결과를 반환합니다. CloudWatch에서 `REPLAYED`를 찾습니다. 이 로그에는 추가 모델 토큰 수가 없습니다. |
| `empty-notice` | 400 | `invalid_input`과 해당 요청 ID를 찾아 Lambda 로그와 맞춥니다. DB에는 이 입력을 저장하지 않습니다. |
| `missing-key` | 403 | Gateway의 응답과 요청 ID를 보관합니다. Gateway에 의해 차단된 요청에는 Lambda 로그가 생기지 않습니다. |

`client_latency_ms`는 PowerShell에서 잰 전체 왕복 시간입니다. 응답의 `latency_ms`는 Lambda가 추출 처리에서 잰 값 또는 기존 기록의 값입니다. **기대와 다른 결과가 있으면 JSON을 먼저 저장한 뒤 스크립트가 실패를 표시**합니다. 연결 오류처럼 HTTP 응답을 못 받으면 표시된 오류와 실행 시각을 별도로 기록합니다.

### 다른 키의 조회 범위까지 확인

1. 팀의 기존 테스트 키 B가 없다면 권한이 있는 사람이 **API Gateway → API keys → Create API key**를 엽니다. 이름을 `coldstart-week13-test-b` 등으로 정하고 **Auto generate**로 생성합니다.
2. **Usage plans → 같은 계획 → Associated API keys → Add API key**에서 새 키를 연결합니다. 연결 전파에 시간이 걸릴 수 있습니다.
3. 위 명령에 `-TestSecondKey`를 추가해 새 ID로 실행합니다. 키 A로 POST·GET을 했을 때 200, 키 B의 같은 ID 조회는 404여야 합니다. 키 B에서 403이 나오면 키가 같은 사용량 계획과 `prod`에 연결됐는지 확인합니다.
4. 이번 시험만을 위해 별도로 만든 키라면 증거 저장 후 **API keys**에서 그 키를 삭제합니다. 팀 공용 키는 담당 일정에 맞춰 관리합니다. [API Gateway 키 만들기](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-setup-api-keys.html)

### DynamoDB 콘솔에서 보기

1. **DynamoDB → Explore items(항목 탐색)**를 클릭하고 Outputs의 `TableName`을 선택합니다.
2. **Query**로 바꾼 뒤 파티션 키 `request_id`에 스크립트 출력의 `week13-...`를 넣어 조회합니다.
3. 한 항목의 `status=SUCCEEDED`, `owner`, `input_masked`, `result`, `model_version`, `expires_at`을 확인합니다. `input_masked`에 `[전화]`가 있고 회의 날짜 표현이 유지됐는지 봅니다.
4. **Tables → 해당 테이블 → Additional settings**에서 TTL 상태와 속성 `expires_at`을 확인합니다. 레코드에 적힌 만료 시점은 생성 시점 + 7일입니다. DynamoDB의 실제 삭제는 백그라운드에서 일어납니다. [DynamoDB 만료 처리](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ttl-expired-items.html)

### CloudWatch 콘솔에서 보기

1. **CloudWatch → Logs Insights**에서 Outputs의 `LogGroupName`을 선택합니다. 방금 시험 시각을 포함하도록 최근 1시간을 고릅니다.
2. 아래의 ID를 스크립트에서 받은 실제 값으로 바꿔 실행합니다. 처음 POST의 `SUCCEEDED`, 같은 키의 GET `LOOKED_UP`, 재시도 `REPLAYED`를 찾습니다. 키 B 시험을 했다면 GET 404가 `REJECTED`입니다. 빈 공지는 별도 ID로 다시 검색합니다.

   ```text
   fields @timestamp, request_id, method, http_status, status, error_type, error_detail,
          function_version, model_version, latency_ms, input_tokens, output_tokens
   | filter request_id = "week13-여기에-실제-ID"
   | sort @timestamp asc
   ```

3. **CloudWatch → Metrics → All metrics → ColdstartExtract**에서 `success_count`·`error_count`는 **Sum**, `latency_ms`는 **Average**로 봅니다. 지표 생성에는 일치하는 호출이 먼저 필요합니다. 앱 지표가 보이지 않으면 리전·시간 범위와 **Log groups → 해당 그룹 → Metric filters**를 확인합니다. 이 지표의 성공 카운트와 지연은 처음 처리한 추출 요청을 기준으로 합니다. 실패 카운트에는 Lambda가 검증을 수행한 400도 포함됩니다.
4. 키 없는 403은 스크립트 응답으로 입증하고, **All metrics → API Gateway**에서 해당 API의 `4XXError` **Sum**을 같은 시간대에 함께 볼 수 있습니다. 이 값은 400·403 등 4xx 전체 건수입니다. 팀 계정에 Gateway 액세스 로그가 이미 구성되어 있다면 해당 로그 그룹에서 응답의 Gateway ID를 찾습니다. [API Gateway 지표](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-metrics-and-dimensions.html)
5. 502가 난 경우 앱 로그의 `error_type`·`error_detail`을 봅니다. `AccessDeniedException`이면 Lambda 역할 정책의 프로필 ARN과 APAC 대상 모델 범위, 학교 계정의 리전 제한을 배포 담당자와 확인합니다. `ThrottlingException`이면 Bedrock 호출 한도와 실행 간격을 봅니다. 의도적인 502·504 확인에는 기존 로컬 모의 테스트를 사용할 수 있습니다.

## 4. 13주차 운영 산출물 · 지표, 부하, 비용

- 13주차 워크북 4~6절의 **동시성 1과 5에서 각 40건**은 우선 워크북의 로컬 시뮬레이션에서 수행합니다. 입력·요청 수·조건을 고정하고 요청 수, 오류율, 평균, p95를 기록합니다. 팀 API의 사용량 계획과 실제 비용을 고려해 클라우드 부하는 별도 합의한 범위에서 실행합니다. 비교하는 실제 처리 요청에는 서로 다른 ID를 씁니다.
- 통합 시험의 실제 POST 지연과 토큰 수를 모을 때는 Logs Insights의 시간 범위를 실험 시간으로 맞추고 아래 쿼리를 사용합니다. **한 건의 평균이나 p95는 첫 점검값**입니다. 표본 수를 함께 기록합니다.

  ```text
  filter method = "POST" and status = "SUCCEEDED"
  | stats count(*) as requests, avg(latency_ms) as avg_ms, pct(latency_ms, 95) as p95_ms,
          avg(input_tokens) as avg_input, avg(output_tokens) as avg_output
  ```

- **운영 문서의 비용 표**에 요청 수와 측정값을 넣습니다. 모델 비용은 `월 모델 호출 수 × (평균 입력 토큰 × 입력 단가 + 평균 출력 토큰 × 출력 단가) ÷ 1,000,000`입니다. 단가는 100만 토큰 기준으로 기록합니다. 1,000건 / 입력 1,000토큰 / 출력 300토큰은 계획서의 예시 가정입니다. Lambda 실행 시간·메모리, API Gateway 전체 호출, DynamoDB 쓰기·강한 일관성 읽기, CloudWatch 로그와 지표는 따로 합산합니다. [Bedrock 요금표](https://aws.amazon.com/bedrock/pricing/)
- **AWS Budgets $5 알림**은 SAM이 만들지 않습니다. 기존 알림을 먼저 확인하고, 팀 계정에서 비용 관리를 맡은 사람이 아래 순서로 설정합니다.
  1. **Billing and Cost Management → Budgets → Create budget → Customize (advanced) → Cost budget**.
  2. **Monthly**, 고정 **USD 5**, 이름 예시 `coldstart-monthly-5usd`를 입력합니다. 공유 계정이면 범위가 팀 프로젝트인지 계정 전체인지 기록합니다.
  3. **Add an alert threshold**에서 Actual, 100%(또는 $5) 및 담당 이메일을 넣고 검토 후 생성합니다. 수신 확인이 표시되면 확인합니다.
  4. 알림 설정·범위·설정 날짜를 기록합니다. 비용 화면에 접근할 수 없다면 배포 또는 비용 담당자의 설정 확인을 기록합니다. 알림은 지출을 표시하는 운영 장치입니다. [AWS 비용 예산 만들기](https://docs.aws.amazon.com/cost-management/latest/userguide/create-cost-budget.html)

## 5. 이번 주 완료 확인

- [ ] 팀 계정·리전·배포 담당, Nova Lite 프로필 확인 또는 권한 제한 기록
- [ ] CloudFormation 출력·배포 버전, Lambda 실행 역할 확인
- [ ] 정상 POST·GET·DynamoDB·CloudWatch를 같은 ID로 연결
- [ ] 빈 공지 400과 키 없는 403 증거, 가능한 경우 두 번째 키 404
- [ ] 평균·p95(표본 수 포함), 토큰과 비용 가정, $5 예산 알림 상태
- [ ] [증거 표](evidence/README.md)에 결과 파일을 연결하고, 주간 시험만을 위해 만든 임시 키를 정리

이번 주 테스트 전용 스택을 유지할지 삭제할지는 팀과 맞춥니다. 삭제하기로 한 경우 증거를 먼저 저장하고, 배포 담당자가 `infra` 안에서 팀 계정·리전·이름을 확인한 뒤 `sam delete --stack-name coldstart-extract --region ap-northeast-2`를 실행합니다. 그다음 CloudFormation, DynamoDB, Lambda, API Gateway, CloudWatch에서 대상 리소스가 정리됐는지 확인합니다. 별도로 만든 키·알림은 해당 콘솔에서 상태를 확인합니다. [SAM 삭제 범위](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-delete.html)
