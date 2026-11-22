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

요청 흐름: 사용자 → API Gateway(API 키) → Lambda(검증·개인정보 제거) → Claude API(일정 추출) → Lambda(형식·근거 검사) → DynamoDB(기록) → 응답. 로그는 CloudWatch.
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
  core.py      입력 검증, 개인정보 마스킹, 결과 검사, 버전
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

### 구조 변경 기록

**1. 모델 호출을 Bedrock Nova Lite에서 Claude API로 변경 (13주차)**

| | 내용 |
|---|---|
| 이유 | TODO: 팀이 확정해 적는다. (초안) 응답 형식을 JSON 스키마로 강제하는 구조화 출력을 쓰기 위해서다 |
| 영향 | API 키라는 비밀값이 생겨 Secrets Manager와 그 비밀값을 읽는 권한이 추가됐다. 모델 비용이 AWS 청구서가 아니라 Claude Console에 따로 잡힌다. 공지 글이 AWS 밖의 API로 나가므로 개인정보를 가린 글만 보낸다. 요청 경로, 저장, 로그 구조는 계획서 그대로다 |
| 대안 | Bedrock Nova Lite(계획서 원안). 키가 필요 없고 권한을 IAM만으로 관리한다. Claude API를 쓸 수 없게 되면 이 안으로 돌아간다 |

## 한계와 개선

TODO: 실제로 돌려 본 뒤 채운다. 지금 알고 있는 한계는 아래와 같다.
- 공지에 적힌 이름은 가리지 못한다. 그래서 기록을 7일 뒤 삭제한다.
- 평가 세트가 20건으로 작다.
- 모델이 AWS 밖의 API라서 그쪽 장애나 지연이 그대로 502/504로 나타난다.
- 여러 날 이어지는 행사는 첫날만 추출한다.

## 제출물 체크 (안내서 8장)

- [ ] 프로젝트 설명서 (이 README)
- [ ] 아키텍처 그림 1쪽
- [ ] 소스 코드: API, AI 처리, 인프라 설정, 시험 코드
- [ ] 실행 방법: 환경, 설치, 환경변수, 배포와 삭제
- [ ] API 명세
- [ ] 운영 증거: 로그, 지표, 권한, 비용, 정상·오류 시험
- [ ] 최종 발표: 5분 데모와 구조 설명
- [ ] 개인 회고: 각자 1쪽 이내
