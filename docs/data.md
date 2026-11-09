# 데이터와 버전 연결

## 저장 구조
| 저장소 | 이름 | 키 | 저장하는 항목 |
|---|---|---|---|
| TODO (S3 / DynamoDB / RDS) | TODO | TODO | TODO |

## 예시 레코드
TODO: 실제 개인정보 없이 형식만

## 저장하지 않는 것과 마스킹
- 저장하지 않는 것: TODO
- 마스킹 또는 요약해서 저장하는 것: TODO
- 보관 기간과 삭제 방법: TODO

## 버전 연결 (안내서 7.2)
| 대상 | 최소 식별 정보 | 이 프로젝트 값 |
|---|---|---|
| 데이터 | `dataset_version` 또는 S3 object version | TODO |
| 코드 | Git commit 또는 release tag | TODO |
| 모델 | `model_version`과 파일 해시 | TODO |
| 컨테이너 | ECR 이미지 태그 또는 digest | TODO (해당 시) |
| 배포 | endpoint, task revision 또는 Lambda version | TODO |
