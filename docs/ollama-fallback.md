# Bedrock 사용이 막혔을 때의 Ollama 연결 설계

이 문서는 수업 프로젝트의 대체 배포 설계다. 기본 배포는 Bedrock Nova Lite를 사용한다. 먼저 배포 계정·서울 리전·추론 프로필 및 **Lambda 실행 역할**을 대조한다. 계정 소유자가 콘솔에서 직접 모델을 호출할 수 있는지와 Lambda의 호출 결과를 각각 확인한다. 계정이나 리전에서 제약을 해결할 수 없는 경우에 대체 경로를 검토한다.

## 연결 구조

`기존 REST API → Lambda → 팀 VPC 내부의 EC2 Ollama → Lambda 검증 → DynamoDB`

기존 API 주소·키 검사·요청 형식과 결과 저장 방식은 유지한다. 대체 구성은 모델 호출 백엔드만 선택할 수 있게 하며, 로컬 Ollama에서 한국어 일정 추출을 확인한 후 EC2로 옮기는 순서로 검증한다.

1. **먼저 로컬에서 모델을 고른다.** 워크북의 Ollama 경로처럼 로컬에서 사용할 수 있는 모델을 내려받아, 가상 공지로 날짜·시각·장소와 근거 문장이 들어 있는 JSON을 반환하는지 확인한다. 채택한 모델의 태그와 실제 버전을 기록한다.
2. **EC2 연결을 준비한다.** Lambda와 Ollama가 같은 VPC에서 통신하도록 구성한다. EC2에는 사설 주소 또는 내부 DNS를 사용하고, Ollama가 해당 인터페이스에서 수신하도록 `OLLAMA_HOST`를 설정한다. EC2 보안 그룹은 Lambda용 보안 그룹에서 오는 TCP 11434만 허용한다. 모델 설치·다운로드가 필요한 경우 설치 경로의 인터넷 접근을 별도로 준비하며, Ollama 호출 포트를 인터넷에 노출하지 않는다.
3. **SAM에 대체 경로를 추가한다.** 배포 파라미터로 백엔드와 대체 모델을 선택하게 하고, 호스트 주소는 환경변수로 전달한다. Ollama를 선택할 때 Lambda에 VPC 서브넷·보안 그룹을 연결한다. Lambda 실행 역할에 VPC 연결에 필요한 네트워크 인터페이스 권한을 추가하고, DynamoDB 게이트웨이 엔드포인트를 Lambda 서브넷의 라우팅 테이블에 연결한다. EC2와 네트워크 리소스의 생성·삭제 범위는 배포 문서에 기록한다. [Lambda VPC 연결과 IAM](https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc.html) · [DynamoDB 엔드포인트](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-ddb.html)
4. **`app/llm.py`에 Ollama 호출을 연결한다.** 사설 주소의 `POST /api/chat`에 모델 태그, system/user 메시지, `stream: false`, 기존 `OUTPUT_SCHEMA`를 `format`으로 전달한다. Bedrock용 프롬프트의 `save_events` 도구 지시는 Ollama용 버전에서 JSON 응답 지시로 바꾼다. 응답의 `message.content`를 JSON으로 읽고, `prompt_eval_count`와 `eval_count`를 기존 입력·출력 토큰 로그에 매핑한다. 연결·모델 오류는 `model_error`, 시간 초과는 `timeout`, 해석 불가 JSON은 `model_format`으로 기존 핸들러에 전달한다. [Ollama Chat API](https://docs.ollama.com/api/chat) · [구조화 출력](https://docs.ollama.com/capabilities/structured-outputs) · [Ollama 바인딩 설정](https://docs.ollama.com/faq)
5. **API 수준에서 승인한다.** 합성 공지의 정상 POST와 같은 ID의 GET, DB 레코드와 로그를 확인한다. 그다음 기존 평가 세트로 필드 정확도 90% 이상과 악의적 유형 실패 0건을 확인하고, 정상 요청 지연 및 EC2 운영 비용을 기록한다. Lambda 제한 시간 안에 들어오는지 예열·첫 요청을 구분해 측정한다. 기본 Bedrock 경로로 복귀할 때는 Ollama용 VPC 연결과 네트워크 권한을 SAM에서 함께 걷어낸다. 별도 관리한 시험 EC2와 네트워크 리소스의 종료 여부도 확인한다.

현재 레포에서는 Bedrock 경로와 공통 검증·저장 코드가 구현돼 있다. 위 단계는 제약이 확인된 경우 적용할 설계이며, Ollama 호출·VPC 배포 검증이 남아 있다.
