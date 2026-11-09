# API 명세

## 엔드포인트
| 메서드 | 경로 | 설명 |
|---|---|---|
| TODO | TODO | TODO |

## 요청
| 필드 | 형식 | 필수 | 설명 |
|---|---|---|---|
| `request_id` | TODO | TODO | 요청을 끝까지 추적하는 고유 식별자 |
| `input` 또는 `input_s3_uri` | TODO | TODO | 직접 입력값 또는 S3에 저장된 입력 위치 |
| `options` | TODO | 선택 | 임계값, 언어, 응답 형식 등 |

## 응답
| 필드 | 형식 | 설명 |
|---|---|---|
| `request_id` | | 요청과 같은 값 |
| `prediction` 또는 `answer` | | AI 처리 결과 |
| `model_version` | | 결과를 만든 모델 또는 프롬프트 버전 |
| `latency_ms` | | 요청 처리 시간 |
| `error` | | 실패 유형과 사용자가 이해할 수 있는 메시지 |

## 오류 코드
| HTTP 상태 | `error` 유형 | 언제 | 사용자 메시지 |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## 호출 예시
### 정상
TODO: 요청과 응답

### 오류
TODO: 요청과 응답
