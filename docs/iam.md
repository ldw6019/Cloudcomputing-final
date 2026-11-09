# IAM과 개인정보

## 호출 주체와 실행 주체
API를 호출할 권한과, 실행 중 AWS 자원에 접근할 권한은 다르다.

| 구분 | 주체 | 어떻게 인증·허용하는가 |
|---|---|---|
| 호출 | TODO (사용자, 클라이언트) | TODO |
| 실행 | TODO (Lambda 실행 역할, ECS Task Role 등) | TODO |

## 역할별 권한
| 역할 | Action | Resource | 필요한 이유 |
|---|---|---|---|
| TODO | TODO | TODO (와일드카드 최소화) | TODO |

## 비밀값 관리
- 저장 위치: TODO
- 코드·저장소에는 이름만 둔다 ([../.env.example](../.env.example))

## 개인정보
- 수집하는 것과 목적: TODO
- 수집하지 않는 것: TODO
- 보관 기간과 삭제 방법: TODO
- 로그·S3에 원문이 남지 않게 하는 방법: TODO
