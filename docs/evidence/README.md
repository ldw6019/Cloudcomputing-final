# 실행 증거

캡처와 로그를 여기에 둔다. 파일 이름: `YYYYMMDD_무엇.png` (예: `20261120_정상요청.png`)

`.txt` 파일은 실제 터미널 출력에서 옮긴 것이다. 계정 ID와 API 키 값만 가렸고 나머지는 고치지 않았다.

올리기 전에 가린다: 계정 ID, 액세스 키, 개인 이메일, 실제 개인정보.

## 매주 남길 것
매주 한 번 전체 요청 흐름을 실제로 실행하고, 성공 화면 1장과 오류 기록 1장을 남긴다.

| 주차 | 실행한 날 | 성공 화면 | 오류 기록 |
|---|---|---|---|
| 13 | 2026-11-25 (첫 배포, 실제 호출) | `20261125_3_2차배포_extract-v2_응답.txt` (200, 날짜와 장소가 맞음). 화면 캡처는 TODO | `20261125_2_첫호출_extract-v1_응답과_로그.txt` (일정 0건, 로그에서 원인 확인). 400·403 호출은 TODO |
| 14 | TODO | | |
| 15 | TODO | | |

## 최종 제출용 목록
| 무엇을 증명하는가 | 찍을 화면 | 파일 |
|---|---|---|
| 정상 요청 | 호출과 응답 (`request_id`, `model_version`, `latency_ms`가 보이게) | TODO |
| 저장 결과 재확인 | `GET /requests/{request_id}` 응답, DynamoDB 항목 | TODO |
| 잘못된 입력 | 빈 공지 → 400 | TODO |
| 인증 | 키 없는 호출 → 403 | TODO |
| 결과 접근 범위 | 다른 API 키로 `GET /requests/{request_id}` → 404 | TODO |
| 결과 검사 | 로그의 `dropped_reasons` (형식·의미 검증에서 버린 이유) | `20261125_2_첫호출_extract-v1_응답과_로그.txt` (`weekday` 1) |
| 외부 서비스 실패 | 없는 모델 ID로 배포한 뒤 호출 → 502, 로그의 `error_type`과 `error_detail` | TODO |
| 공지 속 지시문 | 지시를 따르지 않은 응답 | TODO |
| 로그 | `request_id`로 찾은 로그 한 줄 | `20261125_2_첫호출_extract-v1_응답과_로그.txt` (`sam logs` 출력). 콘솔 화면 캡처는 TODO |
| 지표 | `success_count`, `error_count`, `latency_ms` 그래프 | TODO |
| 권한 | Lambda 실행 역할의 정책, 팀원 IAM 사용자 권한 | TODO |
| 비용 | Billing 화면 (Bedrock 포함) | TODO |
| 배포 | `sam deploy` 출력, Lambda 버전 | `20261125_1_첫배포_sam_deploy.txt` (버전 1), `20261125_3_2차배포_extract-v2_응답.txt` (버전 2), `20261125_5_3차배포_extract-v3.txt` (버전 3) |
| 재현 | 삭제 후 다시 배포한 출력 | TODO |
| 자원 정리 | `sam delete` 출력, 삭제 뒤 콘솔 | TODO |
| 품질 | 평가 실행 결과 (필드 정확도, 악의적 유형 실패) | `20261125_eval_extract-v3.json` (2차 실행의 건별 결과, 73.1%, 미달). 프롬프트를 고친 과정은 `20261125_4_프롬프트_v2_v3_비교.txt` |
| SageMaker 제한 근거 | 9주차 `ResourceLimitExceeded` 화면 | `docs/plan/rle.png` |
