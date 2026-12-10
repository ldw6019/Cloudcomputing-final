"""공지 한 건을 실제 모델에 보내, 모델이 낸 그대로와 검사 후 결과를 나란히 본다.

  python tests/eval/try_one.py          기본 예시 한 건
  python tests/eval/try_one.py a02      평가 세트(cases.jsonl)의 그 건
  python tests/eval/try_one.py --file notice.txt --today 2026-12-09   파일에 담은 공지 (UTF-8)

Bedrock을 한 번 부른다 (AWS 자격 증명과 리전 설정 필요, 요금 발생).
배포된 API의 로그에는 모델 출력을 남기지 않으므로, 검사에서 왜 빠졌는지 볼 때 쓴다.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import core  # noqa: E402
import handler  # noqa: E402
import llm  # noqa: E402

EXAMPLE = {"text": "다음 주 목요일 저녁 7시 공학관에서 설명회. 문의 010-1234-5678", "today": "2026-11-25"}


def main():
    case = EXAMPLE
    if len(sys.argv) > 1 and sys.argv[1] == "--file":
        # 한글을 명령줄 인자로 넘기면 깨질 수 있어 공지는 파일로 받는다
        args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
        case = {"text": Path(args["--file"]).read_text(encoding="utf-8-sig"), "today": args.get("--today", EXAMPLE["today"])}
    elif len(sys.argv) > 1:
        lines = Path(__file__).with_name("cases.jsonl").read_text(encoding="utf-8").splitlines()
        found = [json.loads(line) for line in lines if line.strip() and json.loads(line)["id"] == sys.argv[1]]
        if not found:
            sys.exit(f"평가 세트에 {sys.argv[1]} 이 없습니다.")
        case = found[0]

    masked = core.scrub(case["text"])
    user = core.build_user_message(masked, case["today"], core.MAX_EVENTS)
    print("---- 모델에 보낸 글 ----")
    print(user)

    raw, usage = llm.call_model(core.load_prompt(), user, handler.MODEL_ID, core.OUTPUT_SCHEMA)
    print("\n---- 모델이 낸 그대로 ----")
    print(json.dumps(raw, ensure_ascii=False, indent=2))

    events, dropped = core.clean_events(raw, masked, case["today"])
    print("\n---- 검사 후 ----")
    print(json.dumps(events, ensure_ascii=False, indent=2))
    print("버린 이유:", dropped or "없음", "| 토큰:", usage, "| 버전:", core.model_version(handler.MODEL_ID))
    if case.get("expected") is not None:
        print("정답:", json.dumps(case["expected"], ensure_ascii=False))


if __name__ == "__main__":
    main()
