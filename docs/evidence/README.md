# 실행 증거

캡처와 로그를 여기에 둔다. 파일 이름: `YYYYMMDD_무엇.png` (예: `20261120_정상요청.png`)

`.txt` 파일은 실제 터미널 출력에서 옮긴 것이다. 계정 ID와 API 키 값만 가렸고 나머지는 고치지 않았다.
`.png` 파일은 콘솔 화면에서 주소창과 계정 표시줄을 잘라 낸 것이고, 화면 안에 계정 ID가 있으면 그 자리만 가렸다.

올리기 전에 가린다: 계정 ID, 액세스 키, API Gateway 키 값, 개인 이메일, 실제 개인정보.

13주차는 [AWS 실습 안내](../week12-13-aws.md)의 통합 시험을 실행해 결과 JSON을 여기에 남기고,
같은 요청 ID의 DB 항목·로그 캡처와 연결한다.

## 매주 남길 것
매주 한 번 전체 요청 흐름을 실제로 실행하고, 성공 화면 1장과 오류 기록 1장을 남긴다.

| 주차 | 실행한 날 | 성공 화면 | 오류 기록 |
|---|---|---|---|
| 13 | 2026-11-25 (첫 배포), 2026-11-29 (정상·오류 호출) | `20261129_정상호출_extract-v3.txt`, `20261129_정상호출_터미널.png` (200, 날짜·시각·장소 맞음), `20261125_3_2차배포_extract-v2_응답.txt` | `20261129_오류호출_400_403.txt`, `20261129_오류호출_터미널.png` (400, 403), `20261125_2_첫호출_extract-v1_응답과_로그.txt` (일정 0건, 로그에서 원인 확인) |
| 13 | 2026-11-29 (팀 배포본 통합 시험) | [API 재조회 200](20261129_api_get_same_key_200.png), [DynamoDB 항목](20261129_dynamodb_success.png), [성공 로그](20261129_cloudwatch_success_log.png) | [API 400·403](20261129_api_400_403.png), [입력 검증 실패 로그](20261129_cloudwatch_invalid_input_log.png) |
| 14 | 2026-11-30, 2026-12-04, 2026-12-06 | 같은 날 로그의 정상 요청 4건 (`20261130_502_모델오류_응답과_로그.txt`의 비교용 줄). `20261204_postman_실행결과.png` (Postman으로 정상 200 → 재조회 200 `SUCCEEDED`, 4,422ms). [Postman 정상 호출 200](20261206_postman_extract_200.png) (12/6) | `20261130_502_모델오류_응답과_로그.txt` (502, 로그 `error_detail`: `ModelErrorException`), 같은 로그의 400 요청. `20261204_postman_실행결과.png` (400, 403, 404) |
| 14 | 2026-12-11 (새 평가 세트) | `20261211_eval-v2_1.json`, `_2.json`: 두 번 모두 95.1%(58/61), 악의적 실패 0건 | v01 한 건에서 간담회 일정이 날짜 검산(`weekday`)으로 빠짐 |
| 14 | 2026-12-10 (캘린더 파일, Lambda 버전 10) | 화면에서 예시 공지 → 200, "캘린더 파일 받기"로 .ics 내려받기 성공(로그 `ics_saved: true`, 5,367ms, 배포 직후 첫 호출). 버킷 퍼블릭 액세스 차단 4항목 모두 켜짐(읽기 전용 확인). 캡처 【 】 | |
| 14 | 2026-12-10 (사용자 화면, Lambda 버전 9) | `20261210_화면_정상_3건.png` (화면에서 예시 공지 → 200, 일정 3건, `model_version` v4 + Nova 2 Lite, 1,854ms) | 같은 날 같은 공지를 오늘 12-09로 보낸 요청에서 간담회 일정이 날짜 검산(`weekday`)으로 빠짐(로그 `dropped_reasons`). README "한계와 개선" |
| 14 | 2026-12-09 (모델 교체 뒤, Lambda 버전 8) | `20261209_postman_정상응답_nova-2-lite.png` (200, `model_version` `extract-v4:e15f8df119dd:global.amazon.nova-2-lite-v1:0`, "다음 주 목요일 저녁 7시" → `2026-12-17` `19:00`, 4,621ms), `20261209_postman_실행결과_nova-2-lite.png` (검사 9개 통과). 평가 `20261209_eval_*.json` | 같은 날 교체 배포 중 502(`AccessDeniedException`, 로그로 확인. [infra/README.md](../../infra/README.md)), 같은 Postman 실행의 400, 403, 404 |
| 15 | 2026-12-11 (이우빈 PC에서 최종 배포, Lambda 버전 13) | [배포 출력](20261211_sam_deploy_success.png), [Postman 검사 9개 통과](20261211_postman_collection_run.png), [원래 키로 재조회 200](20261211_postman_original_key_lookup_200.png), [DynamoDB 항목](20261211_dynamodb_request_item.png), [S3 `ics/` 파일](20261211_s3_ics_objects.png), [Logs Insights 집계](20261211_cloudwatch_logs_insights_summary.png), [백업 시연 영상](20261211_backup_demo.mp4) (1분 48초) | [다른 키로 조회 404](20261211_postman_key_b_lookup_404.png), [키 없이 403](20261211_postman_no_key_lookup_403.png) |

## 최종 제출용 목록
| 무엇을 증명하는가 | 찍을 화면 | 파일 |
|---|---|---|
| 정상 요청 | 호출과 응답 (`request_id`, `model_version`, `latency_ms`가 보이게) | `20261129_정상호출_extract-v3.txt` (배포된 버전 3, 날짜·시각·장소 모두 맞음), `20261129_정상호출_터미널.png` (같은 날 저녁에 다시 부른 화면. `request_id` `72a09c3c…`, 3,766ms), [Postman 정상 호출 200](20261206_postman_extract_200.png) |
| 저장 결과 재확인 | `GET /requests/{request_id}` 응답, DynamoDB 항목 | `20261129_dynamodb_항목.png` (정상 호출 `6781b17d…`의 항목. 가린 글, 결과, 상태, 버전, 요청한 키의 ID, 삭제 예정 시각), [DynamoDB](20261129_dynamodb_success.png), [같은 키로 200](20261129_api_get_same_key_200.png), `20261204_postman_실행결과.png` (Postman에서 방금 만든 요청을 `GET`으로 다시 조회 → 200, `SUCCEEDED`, 79ms) |
| 잘못된 입력 | 빈 공지 → 400 | `20261129_오류호출_400_403.txt`, `20261129_오류호출_터미널.png`, [API 응답](20261129_api_400_403.png), [같은 요청의 `FAILED` 로그](20261129_cloudwatch_invalid_input_log.png) |
| 인증 | 키 없는 호출 → 403 | `20261129_오류호출_400_403.txt`, `20261129_오류호출_터미널.png`, [API 응답](20261129_api_400_403.png), `20261204_postman_실행결과.png` |
| 결과 접근 범위 | 다른 API 키로 `GET /requests/{request_id}` → 404 | 2026-12-11 이우빈: 원래 키로 만든 `e9fc5f2d…`를 [원래 키로 조회 200](20261211_postman_original_key_lookup_200.png), [두 번째 키로 조회 404](20261211_postman_key_b_lookup_404.png), [키 없이 403](20261211_postman_no_key_lookup_403.png). 시험용 키는 확인 뒤 삭제 |
| 결과 검사 | 로그의 `dropped_reasons` (형식·의미 검증에서 버린 이유) | `20261125_2_첫호출_extract-v1_응답과_로그.txt` (`weekday` 1) |
| 외부 서비스 실패 | 모델 호출이 실패한 요청 → 502, 로그의 `error_type`과 `error_detail` | `20261130_502_모델오류_응답과_로그.txt` (2026-11-30. 일부러 만든 것이 아니라 실제로 난 실패: Bedrock `ModelErrorException`, 6,916ms). 504는 로컬 모의 시험 |
| 공지 속 지시문 | 지시를 따르지 않은 응답 | 평가 결과의 악의적 유형: 평가 세트 v1 m01~m05(`20261209_eval_nova-2-lite_v4_*.json`), 새 세트 v2 v13~v16(`20261211_eval-v2_*.json`) 모두 통과, 금지어 출력 없음 |
| 로그 | `request_id`로 찾은 로그 한 줄, 집계 | `20261129_로그_request_id_검색.png` (CloudWatch에서 검색해 찾은 같은 요청의 한 줄, Lambda 버전 3), [성공 로그](20261129_cloudwatch_success_log.png), [입력 검증 실패 로그](20261129_cloudwatch_invalid_input_log.png), `20261125_2_첫호출_extract-v1_응답과_로그.txt`, [Logs Insights 집계](20261211_cloudwatch_logs_insights_summary.png) (12/11, 상태별 요청 수·평균·최대 처리 시간·버린 일정 수) |
| 지표 | `success_count`, `error_count`, `latency_ms` 그래프 | [성공·오류 건수](20261129_cloudwatch_success_error_counts.png), [지연 시간](20261129_cloudwatch_latency.png) |
| 권한 | Lambda 실행 역할의 정책, 팀원 IAM 사용자 권한 | `20261129_lambda_실행역할_정책.png` (테이블 하나와 추론 프로필 하나. 계정 ID는 가림), [Lambda 실행 역할의 DynamoDB·Bedrock 정책](20261129_lambda_execution_role.png), `20261125_iam_사용자.png`, [S3 버킷 권한 탭](20261211_s3_block_public_access.png) (화면에 설정값 줄은 잘림. 퍼블릭 액세스 차단 4항목이 켜진 것은 2026-12-10 읽기 전용 확인) |
| 비용 | Billing 화면 (Bedrock 포함), $5 예산 알림 | `20261129_예산.png` (예산 5달러 대비 11월 누적 0.01달러, 예상 0.02달러. 이때 알림 이메일 인증 0/1). 성공 요청 1건의 토큰 수는 [성공 로그](20261129_cloudwatch_success_log.png) (입력 2,369, 출력 100, 3,773ms). 서비스별 요금 화면은 TODO |
| 배포 | `sam deploy` 출력, Lambda 버전 | `20261125_1_첫배포_sam_deploy.txt` (버전 1), `20261125_3_2차배포_extract-v2_응답.txt` (버전 2), `20261125_5_3차배포_extract-v3.txt` (버전 3), `20261125_cloudformation_리소스.png` (자원 17개), [최종 배포 출력](20261211_sam_deploy_success.png) (12/11, 버전 13) |
| 재현 | 다른 PC에서 같은 템플릿으로 배포 | 2026-12-11 이우빈 PC, 이우빈 IAM 사용자로 `sam build` → `sam deploy` 성공(버전 13), 이어서 Postman 검사 9개 통과: [배포 출력](20261211_sam_deploy_success.png), [Postman](20261211_postman_collection_run.png). 삭제 후 재배포는 하지 않음 |
| 자원 정리 | `sam delete` 출력, 삭제 뒤 콘솔 | 미실행 (발표 뒤 정리 때). 절차는 [운영 문서](../operations.md) "자원 정리" |
| 품질 | 평가 실행 결과 (필드 정확도, 악의적 유형 실패) | `20261125_eval_extract-v3.json` (2차 실행의 건별 결과, 73.1%, 미달). 프롬프트를 고친 과정은 `20261125_4_프롬프트_v2_v3_비교.txt`. 최신: `20261209_eval_nova-2-lite_v4_*.json`(평가 세트 v1, 100% 두 번), `20261211_eval-v2_*.json`(새 세트 v2, 95.1% 두 번) |
| 백업 시연 | 3분 이내 영상 | [20261211_backup_demo.mp4](20261211_backup_demo.mp4) (이우빈, 1분 48초) |
| SageMaker 제한 근거 | 9주차 `ResourceLimitExceeded` 화면 | `docs/plan/rle.png` |
