"""로컬 시험. AWS와 Claude API를 부르지 않는다 (저장소는 메모리, 모델은 가짜).

실행: 저장소 루트에서  python -m pytest tests -q
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import core  # noqa: E402
import handler  # noqa: E402
import llm  # noqa: E402
from store import MemoryStore  # noqa: E402

NOTICE = "동아리 정기 회의 공지입니다. 11월 27일 금요일 오후 7시에 학생회관 2층 동아리방에서 진행합니다. 문의 010-1234-5678"
GOOD = {"events": [{
    "title": "동아리 정기 회의", "date": "2026-11-27", "start": "19:00", "end": None,
    "place": "학생회관 2층 동아리방", "evidence": "11월 27일 금요일 오후 7시에 학생회관 2층 동아리방에서 진행합니다.",
}]}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(handler, "STORE", MemoryStore())
    monkeypatch.setattr(handler, "call_model", lambda *a: (GOOD, {"input_tokens": 100, "output_tokens": 30}))


def post(body):
    out = handler.lambda_handler({"httpMethod": "POST", "resource": "/extract", "body": json.dumps(body)}, None)
    return out["statusCode"], json.loads(out["body"])


def get(request_id):
    out = handler.lambda_handler({"httpMethod": "GET", "resource": "/requests/{request_id}",
                                  "pathParameters": {"request_id": request_id}}, None)
    return out["statusCode"], json.loads(out["body"])


def body(text=NOTICE, today="2026-11-23", **extra):
    return {"input": {"text": text, "today": today}, **extra}


# ---------- 정상 요청 ----------
def test_ok_response_has_contract_fields():
    status, out = post(body())
    assert status == 200
    assert out["error"] is None
    assert out["request_id"] and out["latency_ms"] >= 0
    assert out["model_version"].startswith("extract-v1:")
    assert out["prediction"]["events"][0]["date"] == "2026-11-27"


def test_saved_result_can_be_read_again():
    _, out = post(body(request_id="demo-1"))
    status, saved = get("demo-1")
    assert status == 200
    assert saved["status"] == "SUCCEEDED"
    assert saved["prediction"] == out["prediction"]


def test_same_request_id_calls_model_once(monkeypatch):
    calls = []
    monkeypatch.setattr(handler, "call_model", lambda *a: calls.append(1) or (GOOD, {}))
    first = post(body(request_id="same"))
    second = post(body(request_id="same"))
    assert len(calls) == 1
    assert second[0] == 200 and second[1]["prediction"] == first[1]["prediction"]


def test_personal_info_is_masked_before_model_and_store(monkeypatch):
    seen = {}
    monkeypatch.setattr(handler, "call_model", lambda system, user, *a: seen.update(user=user) or (GOOD, {}))
    post(body(request_id="mask"))
    assert "010-1234-5678" not in seen["user"] and "[전화]" in seen["user"]
    assert "010-1234-5678" not in handler.STORE.items["mask"]["input_masked"]


# ---------- 오류 요청 ----------
@pytest.mark.parametrize("bad", [
    body(text="   "),
    body(text="가" * 1501),
    body(today="2026/11/23"),
    body(today="2026-02-30"),
    body(options={"max_events": 9}),
    {"input": "문자열"},
])
def test_invalid_input_is_400_without_model_call(monkeypatch, bad):
    monkeypatch.setattr(handler, "call_model", lambda *a: pytest.fail("모델을 부르면 안 된다"))
    status, out = post(bad)
    assert status == 400
    assert out["error"]["type"] == "invalid_input"
    assert out["request_id"] and out["model_version"]


def test_body_that_is_not_json_is_400():
    out = handler.lambda_handler({"httpMethod": "POST", "resource": "/extract", "body": "{"}, None)
    assert out["statusCode"] == 400


@pytest.mark.parametrize("kind,expected", [("timeout", 504), ("model_error", 502), ("model_format", 502)])
def test_model_failure_is_recorded(monkeypatch, kind, expected):
    def fail(*a):
        raise llm.ModelError(kind)

    monkeypatch.setattr(handler, "call_model", fail)
    status, out = post(body(request_id="fail"))
    assert status == expected and out["error"]["type"] == kind
    assert get("fail")[1]["status"] == "FAILED"


def test_wrong_shape_from_model_is_502(monkeypatch):
    monkeypatch.setattr(handler, "call_model", lambda *a: ({"items": []}, {}))
    status, out = post(body())
    assert status == 502 and out["error"]["type"] == "model_format"


def test_unknown_request_id_is_404():
    status, out = get("nothing")
    assert status == 404 and out["error"]["type"] == "not_found"


# ---------- 결과 검사 ----------
def test_event_without_evidence_in_notice_is_dropped():
    made_up = {"events": GOOD["events"] + [{
        "title": "지어낸 일정", "date": "2026-12-01", "start": None, "end": None, "place": None,
        "evidence": "공지에 없는 문장",
    }]}
    events, dropped = core.clean_events(made_up, core.scrub(NOTICE))
    assert len(events) == 1 and dropped == 1


def test_bad_date_and_time_are_cleaned():
    raw = {"events": [
        {**GOOD["events"][0], "date": "2026-13-40"},
        {**GOOD["events"][0], "start": "7시", "end": "20:00"},
    ]}
    events, dropped = core.clean_events(raw, core.scrub(NOTICE))
    assert dropped == 1
    assert events[0]["start"] is None and events[0]["end"] is None


def test_max_events_limits_the_list():
    raw = {"events": [dict(GOOD["events"][0], date=f"2026-12-0{i}") for i in range(1, 6)]}
    events, _ = core.clean_events(raw, core.scrub(NOTICE), max_events=2)
    assert [e["date"] for e in events] == ["2026-12-01", "2026-12-02"]


# ---------- 개인정보 마스킹 ----------
@pytest.mark.parametrize("text,hidden,label", [
    ("문의 010-1234-5678", "010-1234-5678", "[전화]"),
    ("메일 someone@example.com 으로", "someone@example.com", "[메일]"),
    ("신청 https://example.com/apply?id=3", "example.com", "[링크]"),
    ("계좌 110-123-456789 입금", "110-123-456789", "[번호]"),
    ("학번 20261234 제출", "20261234", "[번호]"),
])
def test_scrub_hides_personal_info(text, hidden, label):
    out = core.scrub(text)
    assert hidden not in out and label in out


def test_scrub_keeps_dates_and_times():
    text = "2026-12-11까지 제출, 12월 3일(목) 14:00~16:00 공학관 301호"
    assert core.scrub(text) == text


# ---------- 버전 ----------
def test_model_version_has_prompt_hash_and_model_id():
    version, digest, model_id = core.model_version("some-model").split(":")
    assert version == "extract-v1" and len(digest) == 12 and model_id == "some-model"
