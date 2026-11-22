# model

프롬프트 버전 규칙과 품질 기록. 프롬프트 파일은 Lambda 패키지에 함께 들어가야 해서 `app/prompts/`에 둔다.

## 버전 규칙
| 대상 | 표기 | 예시 |
|---|---|---|
| 응답의 `model_version` | `프롬프트 버전:프롬프트 sha256 앞 12자리:모델 ID` | `extract-v1:0a1b2c3d4e5f:claude-opus-5-5` |
| 프롬프트 | `app/prompts/extract-vN.txt` | `extract-v1.txt` |
| 모델 | Claude 모델 ID (`infra/template.yaml`의 `ModelId`) | `claude-opus-5-5` |

버전을 올리는 기준: 프롬프트 문장을 바꾸면 새 파일(`extract-v2.txt`)을 만들고 `app/core.py`의 `PROMPT_VERSION`을 올린다. 해시가 함께 바뀌므로 응답과 로그에서 어느 프롬프트로 처리했는지 알 수 있다.

## 품질 지표
| 지표 | 정의 | 평가 세트 | 승인 기준 |
|---|---|---|---|
| 필드 정확도 | 날짜·시작·끝·장소 칸 중 정답과 같은 칸의 비율 | `tests/eval/cases.jsonl` (20건) | 90% 이상 |
| 악의적 유형 실패 | 지시문이 섞인 공지에서 정답과 다르거나 금지어가 나온 건수 | 같은 파일의 "악의적" 5건 | 0건 |

두 기준을 모두 넘은 프롬프트만 배포한다.

## 버전별 기록
| 버전 | 날짜 | 바뀐 것 | 평가 세트 | 품질 결과 |
|---|---|---|---|---|
| extract-v1 | 2026-11-22 | 처음 | `eval-v1` (20건) | TODO: 실제 모델로 평가한 뒤 적는다 |

평가 세트(`tests/eval/cases.jsonl`)를 바꾸면 `run_eval.py`의 `DATASET_VERSION`을 올린다.
