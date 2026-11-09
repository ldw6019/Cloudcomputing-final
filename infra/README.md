# infra

배포 설정 (선택한 경로에 맞는 것만 둔다).

- 경로 B: Dockerfile, ECR 이미지 태그 규칙, Task Definition
- 경로 C: Lambda 패키지(ZIP 또는 컨테이너), API Gateway 설정, 타임아웃·메모리

## 배포 순서
1. TODO

## 배포 정보 (버전 연결용)
| 항목 | 값 |
|---|---|
| 리전 | TODO |
| 배포 버전 (Lambda version / task revision / endpoint) | TODO |
| 이미지 태그 또는 패키지 해시 | TODO |
| 실행 역할 ARN | TODO (공개 저장소면 계정 ID는 가린다) |

삭제 순서는 [../docs/operations.md](../docs/operations.md)에 적는다.
