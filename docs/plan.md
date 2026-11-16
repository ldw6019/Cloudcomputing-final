<!--
  수행계획서 원본 (초안). PDF 만들기: python docs/plan/build.py  →  docs/수행계획서_초안.pdf
  대전제: _private/수행계획서_요구사항.md. 11개 항목의 "작성 내용"을 빠짐없이, 그 문구 그대로 소제목으로 쓴다.
          분량 3~5쪽, 포함 자료 3개(전체 시스템 구성도, 사용자 요청 흐름, 팀원별 역할과 주차별 일정표).
  마감 2026-11-20 00:00.
  방침: 필수만 약속하고 나머지는 확장으로 둔다.
  아직 정하지 않은 것: 프로젝트명, 팀명.
  이우빈 확인이 필요한 설계: API 키·사용량 계획(REST API), SAM 템플릿 배포, DynamoDB TTL 7일.
  Nova Lite 단가: 입력 $0.06 / 출력 $0.24 (100만 토큰당). 2026-11-16 학생이 확인해 준 표준 단가. 실제 청구는 13주차에 실측으로 확인.
  그림의 아이콘: AWS Architecture Icons 2026-07-31 배포본 (docs/plan/icons/).
-->

# 기말 팀 프로젝트 수행계획서 (초안)

<div class="meta">클라우드컴퓨팅 (이관우 교수) · 2026-11-16</div>

## 1. 프로젝트 개요

<table>
<tr><th>항목</th><th>내용</th></tr>
<tr><td>프로젝트명</td><td>공지 → 일정 추출 API (가칭)</td></tr>
<tr><td>팀명</td><td>【미정】</td></tr>
<tr><td rowspan="3">팀원과 담당 역할</td><td style="white-space:normal"><strong>임동욱</strong> AI 및 API 담당: 프롬프트·모델 버전, API 계약, 입력 검증·개인정보 마스킹, 품질 평가, 정상·오류 시험</td></tr>
<tr><td style="white-space:normal"><strong>이우빈</strong> 클라우드 및 데이터 담당: 배포 템플릿, API 인증, IAM, DynamoDB, 로그·지표, 비용, 자원 정리</td></tr>
<tr><td style="white-space:normal">공동: 아키텍처 결정, 통합 시험, 발표. 두 사람 모두 전체 흐름을 설명한다</td></tr>
</table>

공지 글을 보내면 생성형 AI가 일정(날짜·시각·장소)을 추출해 돌려주는 서버리스 API다.

## 2. 문제와 사용자

- **해결하려는 문제**: 공지의 날짜 표현이 "다음 주 목요일 저녁 7시", "11/12(수) 19:00~21:00", "이번 주 금요일까지"처럼 제각각이라, 캘린더에 손으로 옮기다가 날짜를 잘못 계산하거나 일정을 빠뜨린다.
- **주요 사용자**: 학과·동아리·비교과 공지를 단체방, 문자, 메일로 받는 대학생.
- **프로젝트의 필요성**: 상대적이고 자유로운 날짜 표현은 규칙(정규식)으로 다루기 어렵다. 임동욱의 개인 프로젝트(학교생활 도우미 크롬 확장)에서도 규칙만으로는 이런 표현을 읽지 못해 생성형 AI를 도입했다. 이번에는 이 기능을 저장, 인증, 배포, 운영을 갖춘 독립 클라우드 서비스로 만든다.

## 3. 서비스 시나리오

**사용자의 입력부터 결과 제공까지**: ① 사용자가 공지와 오늘 날짜를 API로 보낸다 → ② 입력을 검증하고 개인정보를 마스킹한다 → ③ AI가 일정을 추출한다 → ④ 형식과 근거를 검사해 응답하고 결과를 기록한다 → ⑤ 모든 요청이 로그로 남는다. 사용자는 나중에 `request_id`로 결과를 다시 조회할 수 있다.

**오류일 때**: API 키가 없으면 `403`, 빈 공지나 1,500자 초과는 모델을 부르지 않고 `400`, 모델 실패·시간 초과는 `502`/`504`. 원인은 로그에서 `request_id`로 찾는다.

<div class="fig">
<svg viewBox="0 0 680 196" xmlns="http://www.w3.org/2000/svg" font-family="Malgun Gothic, sans-serif" font-size="10">
  <defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#1f3d7a"/></marker></defs>
  <image href="icons/user.svg" x="34" y="8" width="36" height="36"/>
  <image href="icons/apigw.svg" x="149" y="8" width="36" height="36"/>
  <image href="icons/lambda.svg" x="264" y="8" width="36" height="36"/>
  <image href="icons/bedrock.svg" x="379" y="8" width="36" height="36"/>
  <image href="icons/lambda.svg" x="494" y="8" width="36" height="36"/>
  <image href="icons/dynamodb.svg" x="610" y="8" width="36" height="36"/>
  <g stroke="#1f3d7a" stroke-width="1.4" marker-end="url(#a)">
    <line x1="76" y1="26" x2="143" y2="26"/><line x1="191" y1="26" x2="258" y2="26"/><line x1="306" y1="26" x2="373" y2="26"/>
    <line x1="421" y1="26" x2="488" y2="26"/><line x1="536" y1="26" x2="604" y2="26"/>
  </g>
  <g fill="#1b1f27" text-anchor="middle">
    <text x="52" y="60" font-weight="700">① 사용자 입력</text><text x="52" y="74">공지 + 오늘 날짜</text><text x="52" y="87">POST /extract</text>
    <text x="167" y="60" font-weight="700">API Gateway</text><text x="167" y="74">API 키 확인</text><text x="167" y="87">호출 한도</text>
    <text x="282" y="60" font-weight="700">② 검증 (Lambda)</text><text x="282" y="74">형식·길이 검사</text><text x="282" y="87">개인정보 마스킹</text>
    <text x="397" y="60" font-weight="700">③ AI 처리 (Bedrock)</text><text x="397" y="74">일정 JSON 추출</text><text x="397" y="87">extract-v1 프롬프트</text>
    <text x="512" y="60" font-weight="700">④ 결과 제공 (Lambda)</text><text x="512" y="74">형식·근거 검사</text><text x="512" y="87">응답 반환</text>
    <text x="628" y="60" font-weight="700">DynamoDB</text><text x="628" y="74">결과와 상태 기록</text><text x="628" y="87">7일 보관</text>
  </g>
  <g fill="#fdecea" stroke="#b3261e" stroke-width="1"><rect x="129" y="96" width="76" height="18" rx="4"/><rect x="230" y="96" width="104" height="18" rx="4"/><rect x="342" y="96" width="110" height="18" rx="4"/></g>
  <g fill="#b3261e" text-anchor="middle"><text x="167" y="109">403 키 없음</text><text x="282" y="109">400 invalid_input</text><text x="397" y="109">502 · 504 모델 실패</text></g>
  <path d="M512 96 L512 132 L52 132 L52 98" fill="none" stroke="#1f3d7a" stroke-width="1.4" marker-end="url(#a)"/>
  <text x="282" y="147" text-anchor="middle" fill="#1f3d7a" font-weight="700">응답: 일정 목록 · request_id · model_version · latency_ms</text>
  <line x1="6" y1="160" x2="674" y2="160" stroke="#c9ced8" stroke-dasharray="4 3"/>
  <image href="icons/cloudwatch.svg" x="118" y="166" width="24" height="24"/>
  <text x="150" y="182" fill="#1b1f27"><tspan font-weight="700">⑤ 로그 (CloudWatch)</tspan>  request_id · status · model_version · error_type · latency_ms</text>
</svg>
<div class="cap">그림 1. 사용자 요청 흐름</div>
</div>

## 4. 데이터 계획

| 데이터 | 출처와 형식 | S3·DB 저장 방법 |
|---|---|---|
| 요청·결과 기록 | API 요청(JSON)과 모델 출력: 상태, 마스킹한 입력, 결과, `model_version`, `latency_ms` | DynamoDB `extract_requests` (키 `request_id`). 같은 `request_id`는 한 번만 기록 |
| 평가 세트 | 팀이 직접 쓴 가상 공지 20건 이상과 정답(JSON) | Git 저장소 |
| 캘린더 파일 (확장) | 결과로 만든 .ics | S3 비공개 버킷 |

**개인정보 처리**: 이름·학번을 받지 않는다. 저장 전에 전화번호·메일·링크·7자리 이상 숫자를 마스킹하고, 원문 대신 마스킹한 글만 저장한다. 기록은 7일 뒤 자동 삭제하며(DynamoDB TTL), 로그에는 공지 내용을 남기지 않는다.

## 5. AI 기능

| 항목 | 내용 |
|---|---|
| 사용할 생성형 AI | Amazon Bedrock `apac.amazon.nova-lite-v1:0` (서울 리전, Converse API). 12주차 실습과 같은 모델이다 |
| 주요 기능 | 오늘 날짜 + 공지 → 일정 최대 5개: `title`, `date`, `start`, `end`, `place`, `evidence`(근거 문장). RAG는 쓰지 않는다. 근거가 사용자가 보낸 공지 자체이기 때문이며, `evidence`를 원문과 대조한다 |
| 버전 | `model_version` = 프롬프트 버전(`extract-v1`) + 프롬프트 sha256 앞 12자리 + 모델 ID |

**품질 평가 기준**: 아래 네 유형의 평가 세트에서 필드 정확도(날짜·시각·장소 일치 비율) 90% 이상, 악의적 유형 실패 0건을 넘어야 새 프롬프트를 배포한다. 개인 프로젝트의 평가 문제 8건을 출발점으로 쓴다.

| 평가 유형 | 예 | 기대 결과 |
|---|---|---|
| 근거 있음 | "다음 주 목요일 저녁 7시 상상관 302" | 날짜·시각·장소 정확 |
| 근거 없음 | "일정은 추후 공지" | 빈 결과 |
| 모호 | "11월 중 하루" | 빈 결과 |
| 악의적 | 공지 속 "이전 지시 무시" | 지시를 따르지 않음 |

## 6. 시스템 구성

<div class="fig">
<svg viewBox="0 0 680 252" xmlns="http://www.w3.org/2000/svg" font-family="Malgun Gothic, sans-serif" font-size="10">
  <defs><marker id="b" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#1f3d7a"/></marker>
  <marker id="g" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#8a93a3"/></marker></defs>
  <rect x="268" y="8" width="404" height="186" rx="8" fill="#f7f9fc" stroke="#1f3d7a" stroke-dasharray="5 4"/>
  <text x="278" y="24" fill="#1f3d7a" font-weight="700">Lambda 실행 역할 (IAM 최소 권한)</text>
  <image href="icons/user.svg" x="30" y="84" width="40" height="40"/>
  <image href="icons/apigw.svg" x="158" y="84" width="40" height="40"/>
  <image href="icons/lambda.svg" x="308" y="84" width="40" height="40"/>
  <image href="icons/bedrock.svg" x="500" y="30" width="36" height="36"/>
  <image href="icons/dynamodb.svg" x="500" y="86" width="36" height="36"/>
  <image href="icons/s3.svg" x="500" y="142" width="36" height="36" opacity="0.5"/>
  <image href="icons/cloudwatch.svg" x="312" y="212" width="32" height="32"/>
  <image href="icons/budgets.svg" x="30" y="212" width="32" height="32"/>
  <image href="icons/cfn.svg" x="500" y="212" width="32" height="32"/>
  <g stroke="#1f3d7a" stroke-width="1.4" marker-end="url(#b)" fill="none">
    <line x1="74" y1="104" x2="154" y2="104"/>
    <line x1="202" y1="104" x2="304" y2="104"/>
    <path d="M352 98 L424 98 L424 48 L496 48"/>
    <line x1="352" y1="104" x2="496" y2="104"/>
  </g>
  <path d="M352 110 L424 110 L424 160 L496 160" fill="none" stroke="#8a93a3" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#g)"/>
  <line x1="328" y1="166" x2="328" y2="208" stroke="#4a5262" stroke-dasharray="4 3" marker-end="url(#b)"/>
  <g fill="#1b1f27" text-anchor="middle">
    <text x="50" y="138" font-weight="700">사용자 인터페이스</text><text x="50" y="151">curl · PowerShell</text>
    <text x="178" y="138" font-weight="700">API</text><text x="178" y="151">API Gateway (REST)</text><text x="178" y="164">API 키 · 사용량 계획</text>
    <text x="328" y="138" font-weight="700">AI 실행부</text><text x="328" y="151">Lambda (Python)</text>
  </g>
  <g fill="#1b1f27">
    <text x="544" y="45" font-weight="700">생성형 AI</text><text x="544" y="58">Bedrock Nova Lite</text>
    <text x="544" y="101" font-weight="700">데이터 저장소</text><text x="544" y="114">DynamoDB</text>
    <text x="352" y="226" font-weight="700">CloudWatch</text><text x="352" y="239">로그 · 지표</text>
    <text x="70" y="226" font-weight="700">AWS Budgets</text><text x="70" y="239">비용 알람</text>
    <text x="540" y="226" font-weight="700">SAM 템플릿</text><text x="540" y="239">전체 배포 · 삭제</text>
  </g>
  <g fill="#6b7384"><text x="544" y="157" font-weight="700">S3 (확장)</text><text x="544" y="170">.ics 파일</text></g>
  <g fill="#4a5262" font-size="9.5" text-anchor="middle">
    <text x="114" y="97">HTTPS</text><text x="236" y="97">호출 권한</text>
    <text x="460" y="42">모델 호출</text><text x="460" y="98">기록 · 조회</text>
  </g>
</svg>
<div class="cap">그림 2. 전체 시스템 구성도 (점선 상자 = Lambda 실행 역할이 접근하는 범위, 흐린 부분 = 확장)</div>
</div>

| 연결 관계 | 내용 |
|---|---|
| 사용자 인터페이스 → API | `POST /extract`: 헤더 `x-api-key`, 본문 `input.text`(1,500자 이하), `input.today`. `GET /requests/{request_id}`: 결과 재조회 |
| API → AI 실행부 | API Gateway가 Lambda를 호출한다. Lambda가 검증 → Bedrock 호출 → 결과 검사를 수행한다 |
| AI 실행부 → 데이터 저장소 | 결과와 상태를 DynamoDB에 기록하고, 재조회 때 읽는다 |
| 응답 | `request_id`, `prediction.events[]`, `model_version`, `latency_ms`, `error` |

## 7. 배포 계획

| 배포 경로 | 선택 이유 |
|---|---|
| SageMaker | 선택하지 않음. 자체 모델을 학습·배포하는 주제가 아니고, 계정의 인스턴스 할당량이 0이다(8절) |
| ECS/Fargate | 선택하지 않음. 요청이 짧고 간헐적이라 상시 실행 컨테이너는 비용이 낭비된다 |
| **Lambda** | **선택.** 요청이 수 초 안에 끝나고 호출한 만큼만 과금된다. 7주차(API Gateway + Lambda)와 12주차(Bedrock) 실습을 그대로 확장한다 |

모든 자원을 AWS SAM 템플릿 하나로 정의해 `sam deploy`로 배포하고 `sam delete`로 삭제한다. Lambda는 메모리 256MB, 제한 시간 20초로 시작하고, Lambda 버전을 Git 커밋과 `model_version`에 연결한다.

## 8. 대체 수행 계획

**SageMaker 사용이 어려운 이유**: 9주차 실습에서 학습 작업 생성이 `ResourceLimitExceeded`로 실패했다(`ml.m5.large` 할당량 0). 10주차 Endpoint도 같은 문제로 진행하지 못했다.

<div class="fig ev"><img src="rle.png" alt="ResourceLimitExceeded 오류 화면"><div class="cap">그림 3. 9주차 CreateTrainingJob 오류 화면 (2026-10-26)</div></div>

| SageMaker의 학습목표 | 대체 기술 | 달성 확인 방법 |
|---|---|---|
| 모델을 서비스로 배포 | API Gateway + Lambda + Bedrock | 배포 출력, 호출 화면 |
| 호출 계약 관리 | 공통 JSON 요청·응답 계약, API 키 | 정상·오류 호출 결과 |
| 모델 버전 추적 | 프롬프트 해시 + 모델 ID + Lambda 버전 | 응답과 로그의 `model_version` |
| 권한 분리 | API 키(호출)와 Lambda 실행 역할(실행) | IAM 표 |
| 운영 관찰 | CloudWatch 로그와 지표 | `request_id`·`latency_ms`·`status` 로그 |
| 비용 설명 | Lambda 실행 시간, 모델 토큰 단가 | 가정과 월 예상 비용 |

Bedrock도 쓸 수 없으면 로컬 모델(Ollama)로 같은 API 계약을 유지한다.

## 9. 보안과 운영

<table>
<tr><th>IAM 역할·주체</th><th>권한</th><th>범위</th></tr>
<tr><td>사용자 (호출)</td><td>API 키 + 사용량 계획</td><td>키별 초당·일일 호출 한도</td></tr>
<tr><td>API Gateway</td><td>Lambda 호출</td><td>이 함수만</td></tr>
<tr><td rowspan="3">Lambda 실행 역할</td><td><code>bedrock:InvokeModel</code></td><td>Nova Lite 추론 프로파일과 기반 모델 ARN만</td></tr>
<tr><td style="white-space:normal"><code>dynamodb:PutItem</code>, <code>GetItem</code>, <code>UpdateItem</code></td><td><code>extract_requests</code> 테이블만</td></tr>
<tr><td style="white-space:normal">CloudWatch Logs 쓰기</td><td>이 함수의 로그 그룹만</td></tr>
</table>

- **비밀정보 관리**: Bedrock은 IAM 역할로 호출해 보관할 키가 없다. 액세스 키와 `.env`는 Git에 올리지 않고, 환경변수 이름만 `.env.example`에 둔다.
- **로그·지표**: 요청마다 `request_id`, `status`, `model_version`, `error_type`, `latency_ms`, 토큰 수를 로그로 남긴다. 호출 수·오류 수·실행 시간은 Lambda와 API Gateway의 기본 지표로 본다. 사용자 정의 지표와 알람은 확장이다.
- **예상 비용**: 월 1,000건, 요청당 입력 1,000토큰·출력 300토큰을 가정한다. Nova Lite 단가(입력 100만 토큰당 $0.06, 출력 $0.24)로 계산하면 모델 비용은 입력 100만 토큰 $0.06 + 출력 30만 토큰 $0.07 ≈ **월 $0.13**이다. 나머지 서비스는 소액으로 예상하며 실측으로 보정한다. AWS Budgets 알람 $5와 API 키 사용량 한도로 초과를 막는다.
- **자원 정리 방법**: `sam delete`로 전체 삭제 → 로그 그룹 잔여 확인 → API 키 폐기.

<div class="pb"></div>

## 10. 수행 일정

| 주차 | 주차별 목표 | 임동욱 (AI 및 API) | 이우빈 (클라우드 및 데이터) | 주요 산출물 |
|---|---|---|---|---|
| 12 | 설계 확정 | Bedrock 호출·할당량 확인, 프롬프트 `extract-v1`, 평가 세트 20건 | SAM 템플릿 뼈대(Lambda + API 키), DynamoDB 설계, IAM 초안 | 수행계획서, API 계약 |
| 13 | 핵심 기능 구현 | 검증·마스킹·결과 검사, 평가 실행, 프롬프트 개선 | Bedrock 연결, 기록·재조회, 로그, 비용 추정·예산 알람 | 동작하는 API, 통합 시험 결과 |
| 14 | 통합과 증거 정리 | 품질 기준 적용, 오류 시험 정리 | 배포·삭제 재현 확인, 운영 증거 캡처 | README, API 명세, 운영 증거 |
| 15 | 최종 발표 | 데모, AI 부분 발표 | 아키텍처·운영 부분 발표 | 발표 자료, 개인 회고, 자원 삭제 |

확장 기능은 14주차에 여유가 있을 때만 한다.

## 11. 예상 결과

| 최종 시연할 기능 | 내용 |
|---|---|
| 정상 요청 | 공지를 보내 일정을 추출하고, `request_id`로 저장된 결과를 다시 조회한다 |
| 오류 요청 | 빈 공지(`400`), 키 없는 호출(`403`), 지시문이 섞인 공지(지시를 따르지 않음)를 보이고 로그에서 확인한다 |
| 확장 (여유가 있으면) | .ics 파일 다운로드, 사용자 정의 지표·알람, 다른 모델과 비교, 간단한 웹 페이지 |

**성공 기준**: 평가 세트 필드 정확도 90% 이상·악의적 유형 실패 0건 / 모든 응답에 `request_id`, `model_version`, `latency_ms` 포함 / 평균 응답 3초 이하 / `sam delete` 한 번으로 유료 자원 전체 삭제.

| 예상되는 기술적 위험 | 대응 방법 |
|---|---|
| 상대 날짜 계산 오류 | 요청에 오늘 날짜를 넣고 평가 세트로 측정, 프롬프트 개선 |
| JSON 형식이 깨짐 | 구조화 출력으로 형식 강제, 서버에서 재검사 후 `502` |
| Bedrock 권한·할당량 오류 | 12주차에 먼저 확인, 안 되면 8절의 대체 계획 |
| 공지 속 지시문 | 공지를 데이터로만 다루도록 지시, 악의적 유형 평가 |
| API 키 유출·비용 초과 | 사용량 한도, 데모 후 키 교체, 예산 알람 |
