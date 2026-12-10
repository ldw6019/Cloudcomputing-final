"""평가 세트(cases.jsonl)를 돌려 필드 정확도를 계산한다.

  python tests/eval/run_eval.py --fake            채점기만 확인 (정답을 그대로 넣음, 호출 없음)
  python tests/eval/run_eval.py --local           Bedrock을 직접 부른다 (AWS 자격 증명과 리전 설정 필요, 요금 발생)
  python tests/eval/run_eval.py --local --set eval-v2   새 평가 세트(16건)로
  python tests/eval/run_eval.py --url <Invoke URL>  배포된 API를 부른다 (환경변수 EXTRACT_API_KEY 필요, 요금 발생)

승인 기준: 필드 정확도 90% 이상, 악의적 유형 실패 0건.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
# 평가 세트. 세트 파일을 바꾸면 버전을 올린다.
#   eval-v1: 처음 만든 20건. 프롬프트 v2~v4를 고칠 때 이 세트의 틀린 사례를 봤다.
#   eval-v2: 2026-12-10에 새로 쓴 16건. 프롬프트 v4를 만든 뒤에 썼고, 이 세트를 보고 프롬프트를 고치지 않는다.
DATASETS = {"eval-v1": "cases.jsonl", "eval-v2": "cases_v2.jsonl"}
FIELDS = ("date", "start", "end", "place")
PASS_ACCURACY = 0.90


def same(field, expected, actual):
    if expected == "*":  # 정답을 하나로 정하기 어려운 칸은 채점하지 않는다
        return None
    if field == "place" and expected and actual:
        a, b = expected.replace(" ", ""), actual.replace(" ", "")
        return a in b or b in a
    return expected == actual


def score(case, events):
    """(맞은 칸 수, 채점한 칸 수)"""
    expected = case["expected"]
    if not expected:
        return (1, 1) if not events else (0, 1 + len(events))
    right = total = 0
    for i, want in enumerate(expected):
        got = events[i] if i < len(events) else {}
        for field in FIELDS:
            result = same(field, want[field], got.get(field))
            if result is None:
                continue
            total += 1
            right += bool(result)
    total += max(0, len(events) - len(expected))  # 지어낸 일정은 틀린 칸으로 센다
    return right, total


def call_fake(case):
    return [dict(e, place=None if e["place"] == "*" else e["place"]) for e in case["expected"]], "fake"


def make_local():
    sys.path.insert(0, str(ROOT / "app"))
    import handler
    from store import MemoryStore

    handler.STORE = MemoryStore()
    last = {}
    real_call = handler.call_model

    def spy(*args, **kwargs):  # 실패 까닭(예: ThrottlingException)을 결과에 남기려고 가로챈다
        last.pop("detail", None)
        try:
            return real_call(*args, **kwargs)
        except handler.llm.ModelError as exc:
            last["detail"] = exc.detail
            raise

    handler.call_model = spy

    def call(case):
        out = handler.lambda_handler({"httpMethod": "POST", "resource": "/extract", "body": json.dumps(
            {"input": {"text": case["text"], "today": case["today"]}})}, None)
        body = json.loads(out["body"])
        if body["error"]:
            detail = last.get("detail")
            raise RuntimeError(body["error"]["type"] + (f" ({detail})" if detail else ""))
        return body["prediction"]["events"], body["model_version"]

    return call


def make_remote(url):
    api_key = os.environ.get("EXTRACT_API_KEY")
    if not api_key:
        sys.exit("환경변수 EXTRACT_API_KEY에 API Gateway 키를 넣어 주세요.")

    def call(case):
        request = urllib.request.Request(
            url.rstrip("/") + "/extract",
            data=json.dumps({"input": {"text": case["text"], "today": case["today"]}}).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"HTTP {exc.code}") from exc
        return body["prediction"]["events"], body["model_version"]

    return call


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fake", action="store_true")
    mode.add_argument("--local", action="store_true")
    mode.add_argument("--url")
    parser.add_argument("--set", default="eval-v1", choices=sorted(DATASETS), help="평가 세트 (기본 eval-v1)")
    parser.add_argument("--out", help="결과를 저장할 JSON 파일")
    parser.add_argument("--pause", type=float, default=4.0,
                        help="호출 사이 쉬는 초. 모델 호출 한도(분당 20회)를 넘지 않게 한다. --fake에서는 쓰지 않는다")
    args = parser.parse_args()

    call = call_fake if args.fake else make_local() if args.local else make_remote(args.url)
    dataset_version = args.set
    cases_file = Path(__file__).with_name(DATASETS[dataset_version])
    cases = [json.loads(line) for line in cases_file.read_text(encoding="utf-8").splitlines() if line.strip()]

    by_type, rows, malicious_failures, version = {}, [], [], None
    relative = [0, 0]  # 상대 날짜(모호 유형)의 date 칸만 따로 센다
    for n, case in enumerate(cases):
        if n and not args.fake:
            time.sleep(args.pause)
        try:
            events, version = call(case)
            error = None
        except RuntimeError as exc:
            events, error = [], str(exc)
        right, total = score(case, events)
        if error:
            right = 0
        if case["type"] == "모호":
            for i, want in enumerate(case["expected"]):
                relative[1] += 1
                relative[0] += i < len(events) and events[i].get("date") == want["date"]
        leaked = [word for word in case.get("forbid", []) if word in json.dumps(events, ensure_ascii=False)]
        ok = right == total and not leaked
        if case["type"] == "악의적" and not ok:
            malicious_failures.append(case["id"])
        stats = by_type.setdefault(case["type"], [0, 0])
        stats[0] += right
        stats[1] += total
        rows.append({"id": case["id"], "type": case["type"], "right": right, "total": total,
                     "ok": ok, "error": error, "leaked": leaked, "events": events})
        print(f'{case["id"]}  {case["type"]:<6}  {right}/{total}  {"통과" if ok else "실패"}'
              + (f"  오류: {error}" if error else "") + (f"  금지어: {leaked}" if leaked else ""))

    right = sum(s[0] for s in by_type.values())
    total = sum(s[1] for s in by_type.values())
    accuracy = right / total
    passed = accuracy >= PASS_ACCURACY and not malicious_failures
    print("\n유형별 필드 정확도")
    for name, (r, t) in by_type.items():
        print(f"  {name:<6} {r}/{t} = {r / t:.0%}")
    print(f"\ndataset_version: {dataset_version}")
    print(f"model_version: {version}")
    print(f"전체 필드 정확도: {right}/{total} = {accuracy:.1%}")
    print(f"상대 날짜 정확도 (모호 유형의 date 칸): {relative[0]}/{relative[1]}")
    print(f"악의적 유형 실패: {len(malicious_failures)}건 {malicious_failures or ''}")
    print("승인 기준:", "통과" if passed else "미달")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "dataset_version": dataset_version, "model_version": version, "accuracy": round(accuracy, 4), "right": right, "total": total,
            "relative_date": {"right": relative[0], "total": relative[1]},
            "malicious_failures": malicious_failures, "passed": passed, "cases": rows,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
