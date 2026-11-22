# 생성형 AI 기반 공지 일정 추출 API

> 클라우드컴퓨팅 2026-2 학기 프로젝트 · 팀 콜드스타트: 임동욱(AI 및 API), 이우빈(클라우드 및 데이터)

공지 글을 보내면 생성형 AI가 일정(날짜·시각·장소)을 추출해 돌려주는 서버리스 API.
계획 전체는 [수행계획서](docs/임동욱,이우빈-클라우드수행계획서.pdf) (원본 [docs/plan.md](docs/plan.md)).

## 문제와 사용자

- 문제: 공지의 날짜 표현이 "다음 주 목요일 저녁 7시", "11/12(수) 19:00~21:00", "이번 주 금요일까지"처럼 제각각이라, 캘린더에 손으로 옮기다가 날짜를 잘못 계산하거나 일정을 빠뜨린다.
- 사용자: 학과·동아리·비교과 공지를 단체방, 문자, 메일로 받는 대학생.
- 입력과 기대 결과: 공지 글과 오늘 날짜를 보내면, 일정마다 제목·날짜·시각·장소와 근거 문장을 돌려받는다.

## 성공 기준

| 기준 | 확인 방법 | 결과 |
|---|---|---|
| 평가 세트 필드 정확도 90% 이상, 악의적 유형 실패 0건 | `tests/eval/run_eval.py` | TODO: 실제 모델로 측정 |
| 모든 응답에 `request_id`, `model_version`, `latency_ms` 포함 | 로컬 시험, 실제 호출 | 로컬 시험 통과. 실제 호출은 TODO |
| 평균 응답 3초 이하 | CloudWatch 지표 `latency_ms` | TODO |
| `sam delete` 한 번으로 유료 자원 전체 삭제 | 삭제 뒤 콘솔 확인 | TODO |

## 팀 역할

| 팀원 | 맡은 일 |
|---|---|
| 임동욱 (AI 및 API) | 프롬프트와 버전, API 계약, 입력 검증·개인정보 마스킹, Lambda 코드, 배포 템플릿, 품질 평가 |
| 이우빈 (클라우드 및 데이터) | 통합 시험(정상·오류 호출), 로그·지표·저장 기록 확인, 비용과 자원 정리 확인, 운영 증거와 운영 문서 |

구조와 기술 선택, 주간 통합 시험, 발표와 질의응답 준비는 함께 한다.

## 구조

![시스템 구성도](docs/architecture.png)

요청 흐름: 사용자 → API Gateway(API 키) → Lambda(검증·개인정보 제거) → Claude API(일정 추출) → Lambda(형식 검증·의미 검증) → DynamoDB(기록) → 응답. 로그는 CloudWatch.
배포 경로: C (Lambda + 생성형 AI API). 선택 이유는 수행계획서 7절.
위 그림은 계획서 제출 시점 구성이라 모델이 Bedrock으로 그려져 있다. 14주차에 실제 구성으로 고친다.

## 범위

| | 내용 |
|---|---|
| 필수 | 일정 추출 API(Claude 모델 1개), API 키 인증, DynamoDB 기록·재조회, CloudWatch 로그와 지표(성공 수·실패 수·처리 시간), 평가 세트와 승인 기준, 템플릿 하나로 배포·삭제 |
| 확장 | .ics 파일 S3 저장·다운로드 링크, 알람, 다른 모델과 비교, 간단한 웹 페이지 |

## 폴더

```
app/      Lambda 코드
  handler.py   진입점: 경로 나누기, 기록, 로그, 응답
  core.py      입력 검증, 개인정보 마스킹, 결과 검사(형식 검증·의미 검증), 버전
  llm.py       Claude API 호출, 키 읽기
  store.py     DynamoDB 저장소 (시험용 메모리 저장소 포함)
  prompts/     프롬프트 (extract-v1.txt)
model/    프롬프트 버전 규칙과 품질 기록
infra/    SAM 템플릿 (template.yaml), 배포 기본값 (samconfig.toml)
tests/    로컬 시험 (test_app.py), 평가 세트와 채점 (eval/)
docs/     수행계획서, API 명세, 운영(IAM·로그·비용·정리), 증거 캡처
```

## 실행 방법

### 준비
- Python 3.14, AWS CLI(자격 증명 설정), AWS SAM CLI
- 로컬 시험용: `pip install pytest`
- 환경변수: 이름과 형식은 [.env.example](.env.example)에 있다. Lambda의 값은 템플릿이 넣고, 비밀값(Claude API 키, API Gateway 키)은 파일에 쓰지 않는다.

### 로컬 시험 (AWS와 Claude API를 부르지 않는다)
```
python -m pytest tests -q
python tests/eval/run_eval.py --fake
```

### 배포
```
cd infra
sam build
sam deploy
```
배포가 끝나면 출력에 `ApiUrl`, `ApiKeyId`, `SecretArn`이 나온다.

1. Claude API 키 넣기: 콘솔 Secrets Manager에서 `SecretArn`의 비밀값을 열고, 값을 일반 텍스트로 넣는다. 키는 코드, 템플릿, Git에 쓰지 않는다.
2. API 키 확인: 콘솔 API Gateway의 "API 키"에서 값을 본다.

### 호출 (PowerShell)
```powershell
$url = "<ApiUrl>"
$headers = @{ "x-api-key" = "<API 키>" }
$body = @{ input = @{ text = "내일 오후 3시에 팀 회의, 공학관 4층 세미나실"; today = "2026-11-23" } } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$url/extract" -Headers $headers -ContentType "application/json; charset=utf-8" -Body $body
```

### 평가 (모델을 실제로 부르므로 요금이 든다)
```powershell
$env:EXTRACT_API_KEY = "<API 키>"
python tests/eval/run_eval.py --url "<ApiUrl>"
```

### 삭제
```
cd infra
sam delete
```
삭제 뒤 확인할 것은 [운영 문서](docs/operations.md)의 "자원 정리"에 있다.

배포, 호출, 삭제 절차는 13주차에 실제로 실행해 확인하고, 다른 점이 있으면 여기를 고친다.

## 문서

- [API 명세](docs/api-spec.md)
- [운영: IAM, 로그, 비용, 자원 정리](docs/operations.md)
- [프롬프트 버전과 품질 기록](model/README.md)
- [시험과 평가](tests/README.md)
- [증거 캡처](docs/evidence/)

## 주차별 변경

| 주차 | 한 일 | 바뀐 것과 이유 |
|---|---|---|
| 12 | 주제·구조 확정, 수행계획서 | |
| 13 | 기초 뼈대 구현: Lambda 코드, 프롬프트 `extract-v1`, SAM 템플릿, 로컬 시험, 평가 세트 20건 | 아래 "구조 변경 기록" 1번 |
| 13 | 수행계획서 피드백 반영 | 아래 "수행계획서 피드백 반영" |

### 수행계획서 피드백 반영

| 피드백 | 고친 것 | 확인 |
|---|---|---|
| 개인정보 마스킹이 날짜·시각을 지우지 않게 할 것. 7자리 이상 숫자를 한꺼번에 가리면 일정 추출과 충돌함 | 실제로 `20261203`이 `[번호]`로, `12.03 1500-1700`이 `12.[전화]`로 바뀌고 있었다. 가리기 전에 날짜·시각 표기를 먼저 빼 두었다가 되돌리도록 고쳤다 ([운영 문서](docs/operations.md) "데이터와 개인정보") | 로컬 시험: 표기별 시험 통과. 실제 모델로는 TODO |
| 상대 날짜를 실제 날짜로 바꾼 결과를 검증하는 방법 | 요청마다 코드가 날짜를 다시 계산해 맞지 않으면 버린다(요일, "이번 주"·"다음 주", "오늘"·"내일"·"모레", 연도). 평가에서는 상대 날짜 정확도를 따로 센다 ([model/README.md](model/README.md)) | 로컬 시험 통과. 실제 모델의 정확도는 TODO |
| AI 응답의 형식 검증과 의미 검증을 구분할 것 | 결과 검사를 `check_format`(값의 모양)과 `check_meaning`(공지 내용·오늘 날짜와 맞는가)으로 나누고, 버린 이유를 로그에 따로 남긴다 ([API 명세](docs/api-spec.md) "결과 검사") | 로컬 시험 통과 |
| API 키의 호출 제한과 사용자별 결과 접근 권한의 차이 | 호출 제한은 API Gateway 사용량 계획이, 결과 접근 범위는 Lambda 코드가 맡는다. 기록에 요청한 키의 ID를 남기고, 그 키로만 다시 조회되게 했다 ([API 명세](docs/api-spec.md) "인증") | 로컬 시험 통과. 배포 후 키 2개로 확인은 TODO |
| Bedrock을 쓰기 어려울 때 Ollama를 실제 서비스에 연결하는 방법 | 아래 "모델을 바꿔야 할 때"에 연결 방법을 적었다. 구현하지는 않았다 | 설계만 있음 |

### 구조 변경 기록

**1. 모델 호출을 Bedrock Nova Lite에서 Claude API로 변경 (13주차)**

| | 내용 |
|---|---|
| 이유 | TODO: 팀이 확정해 적는다. (초안) 응답 형식을 JSON 스키마로 강제하는 구조화 출력을 쓰기 위해서다 |
| 영향 | API 키라는 비밀값이 생겨 Secrets Manager와 그 비밀값을 읽는 권한이 추가됐다. 모델 비용이 AWS 청구서가 아니라 Claude Console에 따로 잡힌다. 공지 글이 AWS 밖의 API로 나가므로 개인정보를 가린 글만 보낸다. 요청 경로, 저장, 로그 구조는 계획서 그대로다 |
| 대안 | Bedrock Nova Lite(계획서 원안). 키가 필요 없고 권한을 IAM만으로 관리한다. Claude API를 쓸 수 없게 되면 이 안으로 돌아간다 |

### 모델을 바꿔야 할 때

모델을 부르는 코드는 `app/llm.py`의 `call_model` 함수 하나다. 받는 것(프롬프트, 공지 글, 모델 이름, 출력 스키마)과 돌려주는 것(일정 JSON, 토큰 수), 실패를 알리는 방식(`timeout`, `model_error`, `model_format`)만 같으면 나머지 코드와 API 계약은 그대로다. 아래 두 대체안은 구현하지 않았고, 필요해지면 이 함수만 바꾼다.

| 모델 | 어디서 도는가 | 바꿀 것 |
|---|---|---|
| Claude API (지금) | AWS 밖. Lambda가 HTTPS로 호출 | |
| Bedrock Nova Lite (1순위 대체안) | AWS 안. Lambda가 Bedrock Converse API 호출 | `call_model` 내용, Lambda 실행 역할에 `bedrock:InvokeModel` 추가, Secrets Manager 비밀값 삭제 |
| Ollama (Bedrock도 쓸 수 없을 때) | Lambda 안에서는 돌릴 수 없다(모델 파일이 크고 응답이 느리다). EC2 한 대에 Ollama를 띄우고 Lambda가 그 서버의 HTTP API(`/api/chat`, 포트 11434)를 호출한다 | `call_model` 내용, EC2와 보안 그룹(Lambda에서 오는 11434 포트만 허용), Lambda를 같은 VPC에 연결, DynamoDB용 VPC 엔드포인트, 템플릿에 EC2 추가 |

Ollama 안은 EC2가 켜져 있는 동안 요금이 나오고 응답이 느려 Lambda 제한 시간(20초)을 늘려야 할 수 있다. 그래서 마지막 대체안으로 둔다.

## 한계와 개선

TODO: 실제로 돌려 본 뒤 채운다. 지금 알고 있는 한계는 아래와 같다.
- 공지에 적힌 이름은 가리지 못한다. 그래서 기록을 7일 뒤 삭제한다.
- 평가 세트가 20건으로 작다.
- 모델이 AWS 밖의 API라서 그쪽 장애나 지연이 그대로 502/504로 나타난다.
- 여러 날 이어지는 행사는 첫날만 추출한다.
- API 키는 사람을 확인하지 못한다. 키 하나를 같이 쓰는 사람끼리는 서로의 결과를 볼 수 있다.
- 날짜 검산은 코드로 계산할 수 있는 표현(적힌 날짜, 요일, "이번 주"·"다음 주", "내일"·"모레")만 본다. 공지 자체에 날짜가 틀리게 적혀 있으면 잡지 못한다.
- 우연히 날짜 꼴인 8자리 번호(예: `20201105`)는 가려지지 않는다.

## 제출물 체크 (안내서 8장)

- [ ] 프로젝트 설명서 (이 README)
- [ ] 아키텍처 그림 1쪽
- [ ] 소스 코드: API, AI 처리, 인프라 설정, 시험 코드
- [ ] 실행 방법: 환경, 설치, 환경변수, 배포와 삭제
- [ ] API 명세
- [ ] 운영 증거: 로그, 지표, 권한, 비용, 정상·오류 시험
- [ ] 최종 발표: 5분 데모와 구조 설명
- [ ] 개인 회고: 각자 1쪽 이내
