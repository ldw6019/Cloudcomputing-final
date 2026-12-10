"""로컬 시험. AWS를 부르지 않는다 (저장소는 메모리, 모델은 가짜).

실행: 저장소 루트에서  python -m pytest tests -q
"""
import json
import re
import sys
import unicodedata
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
    monkeypatch.setattr(handler, "FILES", None)
    monkeypatch.delenv("ICS_BUCKET", raising=False)
    monkeypatch.setattr(handler, "call_model", lambda *a: (GOOD, {"input_tokens": 100, "output_tokens": 30}))


TODAY = "2026-11-23"  # 월요일


def caller(key_id):
    """API Gateway가 요청에 붙여 주는 API 키 ID 자리."""
    return {"requestContext": {"identity": {"apiKeyId": key_id}}} if key_id else {}


def post(body, key_id=None):
    out = handler.lambda_handler({"httpMethod": "POST", "resource": "/extract", "body": json.dumps(body),
                                  **caller(key_id)}, None)
    return out["statusCode"], json.loads(out["body"])


def get(request_id, key_id=None):
    out = handler.lambda_handler({"httpMethod": "GET", "resource": "/requests/{request_id}",
                                  "pathParameters": {"request_id": request_id}, **caller(key_id)}, None)
    return out["statusCode"], json.loads(out["body"])


def body(text=NOTICE, today="2026-11-23", **extra):
    return {"input": {"text": text, "today": today}, **extra}


# ---------- 정상 요청 ----------
def test_ok_response_has_contract_fields():
    status, out = post(body())
    assert status == 200
    assert out["error"] is None
    assert out["request_id"] and out["latency_ms"] >= 0
    assert out["model_version"].startswith(core.PROMPT_VERSION + ":")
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


def test_model_gets_a_calendar_instead_of_doing_date_math():
    """상대 날짜는 모델이 계산하지 않고 달력에서 찾는다 (extract-v2)."""
    message = core.build_user_message("다음 주 목요일 저녁 7시 설명회", "2026-11-25", 5)
    assert "오늘 날짜: 2026-11-25 (수요일)" in message
    assert "- 오늘 2026-11-25(수), 내일 2026-11-26(목), 모레 2026-11-27(금)" in message
    assert "- 이번 주: 2026-11-23(월)," in message and "2026-11-29(일)" in message
    assert "- 다음 주: 2026-11-30(월), 2026-12-01(화), 2026-12-02(수), 2026-12-03(목)," in message


def test_calendar_crosses_the_year_end():
    lines = core.calendar_lines("2026-12-31")
    assert "내일 2027-01-01(금)" in lines and "- 다음 주: 2027-01-04(월)," in lines


def test_calendar_agrees_with_the_date_check():
    """달력에 적힌 날짜를 그대로 쓰면 의미 검증(날짜 검산)을 통과해야 한다."""
    today = "2026-11-25"
    for phrase, day in [("다음 주 목요일 저녁 7시", "2026-12-03"), ("이번 주 금요일 오후 3시", "2026-11-27"),
                        ("내일 오전 10시", "2026-11-26"), ("모레 오후 2시", "2026-11-27")]:
        assert day in core.calendar_lines(today)
        raw = {"events": [{"title": "설명회", "date": day, "start": "10:00", "evidence": phrase}]}
        events, dropped = core.clean_events(raw, phrase + " 설명회", today)
        assert len(events) == 1 and not dropped, phrase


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


def test_body_that_is_not_valid_base64_is_400():
    out = handler.lambda_handler({
        "httpMethod": "POST", "resource": "/extract", "body": "!", "isBase64Encoded": True,
    }, None)
    assert out["statusCode"] == 400


@pytest.mark.parametrize("kind,expected", [("timeout", 504), ("model_error", 502), ("model_format", 502)])
def test_model_failure_is_recorded(monkeypatch, kind, expected):
    def fail(*a):
        raise llm.ModelError(kind)

    monkeypatch.setattr(handler, "call_model", fail)
    status, out = post(body(request_id="fail"))
    assert status == expected and out["error"]["type"] == kind
    assert get("fail")[1]["status"] == "FAILED"


def test_model_failure_reason_goes_to_the_log_only(monkeypatch, capsys):
    def fail(*a):
        raise llm.ModelError("model_error", "AccessDeniedException")

    monkeypatch.setattr(handler, "call_model", fail)
    status, out = post(body())
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert status == 502 and line["error_detail"] == "AccessDeniedException"
    assert "AccessDenied" not in json.dumps(out)


def test_wrong_shape_from_model_is_502(monkeypatch):
    monkeypatch.setattr(handler, "call_model", lambda *a: ({"items": []}, {}))
    status, out = post(body())
    assert status == 502 and out["error"]["type"] == "model_format"


def test_unknown_request_id_is_404():
    status, out = get("nothing")
    assert status == 404 and out["error"]["type"] == "not_found"


# ---------- 결과 접근 권한 ----------
def test_result_is_readable_only_with_the_key_that_made_it(capsys):
    post(body(request_id="mine"), key_id="key-a")
    assert get("mine", key_id="key-a")[0] == 200
    status, out = get("mine", key_id="key-b")
    assert status == 404 and out["error"]["type"] == "not_found"  # 없는 것과 똑같이 답한다
    assert out["prediction"] is None and out["model_version"] is None and out["latency_ms"] >= 0
    log = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert log["method"] == "GET" and log["http_status"] == 404 and log["request_id"] == "mine"


def test_gateway_request_without_key_identity_is_rejected(monkeypatch):
    monkeypatch.setattr(handler, "call_model", lambda *a: pytest.fail("모델을 부르면 안 된다"))
    out = handler.lambda_handler({
        "httpMethod": "POST", "resource": "/extract", "requestContext": {"apiId": "test-api"},
        "body": json.dumps(body()),
    }, None)
    assert out["statusCode"] == 403
    assert not handler.STORE.items


def test_other_key_cannot_replay_a_request_id(monkeypatch):
    post(body(request_id="taken"), key_id="key-a")
    monkeypatch.setattr(handler, "call_model", lambda *a: pytest.fail("모델을 부르면 안 된다"))
    status, out = post(body(request_id="taken"), key_id="key-b")
    assert status == 409 and out["error"]["type"] == "conflict" and out["prediction"] is None


# ---------- 결과 검사: 형식 검증 ----------
def test_bad_date_and_time_are_cleaned():
    raw = {"events": [
        {**GOOD["events"][0], "date": "2026-13-40"},
        {**GOOD["events"][0], "start": "7시", "end": "20:00"},
    ]}
    events, dropped = core.clean_events(raw, core.scrub(NOTICE), TODAY)
    assert dropped == {"format": 1}
    assert events[0]["start"] is None and events[0]["end"] is None


def test_max_events_limits_the_list():
    notice = "스터디 일정: 12월 1일, 12월 2일, 12월 3일, 12월 4일, 12월 5일"
    raw = {"events": [dict(GOOD["events"][0], date=f"2026-12-0{i}", evidence=notice) for i in range(1, 6)]}
    events, _ = core.clean_events(raw, notice, TODAY, max_events=2)
    assert [e["date"] for e in events] == ["2026-12-01", "2026-12-02"]


# ---------- 결과 검사: 의미 검증 ----------
def meaning(notice, day, today=TODAY):
    """공지 전체를 근거로 삼은 일정 하나를 검사해, 버린 이유(없으면 None)를 돌려준다."""
    raw = {"events": [{"title": "일정", "date": day, "start": None, "end": None, "place": None,
                       "evidence": notice}]}
    events, dropped = core.clean_events(raw, core.scrub(notice), today)
    return next(iter(dropped), None)


def test_event_without_evidence_in_notice_is_dropped():
    made_up = {"events": GOOD["events"] + [{
        "title": "지어낸 일정", "date": "2026-12-01", "start": None, "end": None, "place": None,
        "evidence": "공지에 없는 문장",
    }]}
    events, dropped = core.clean_events(made_up, core.scrub(NOTICE), TODAY)
    assert len(events) == 1 and dropped == {"evidence": 1}


@pytest.mark.parametrize("notice,day,today,reason", [
    # 적힌 날짜: 월·일이 같아야 한다
    ("12월 3일(목) 14시 중간발표", "2026-12-03", TODAY, None),
    ("12월 3일(목) 14시 중간발표", "2026-12-04", TODAY, "date_mismatch"),
    ("접수 기간 12월 15일부터 17일까지", "2026-12-17", TODAY, None),
    ("2026-12-11까지 서류 제출", "2026-12-12", TODAY, "date_mismatch"),
    ("2027-12-11까지 서류 제출", "2026-12-11", TODAY, "date_mismatch"),
    # 연도: 오늘 기준 1년 안
    ("1월 5일 오전 10시 신년 하례회", "2027-01-05", "2026-12-28", None),
    ("1월 5일 오전 10시 신년 하례회", "2026-01-05", "2026-12-28", "date_range"),
    ("1월 5일 오전 10시 신년 하례회", "2028-01-05", "2026-12-28", "date_range"),
    ("2028년 2월 1일 졸업식", "2028-02-01", TODAY, None),
    ("11월 20일부터 27일까지 신청", "2026-11-20", TODAY, None),  # 이미 시작한 기간은 남긴다
    # 상대 날짜: 요일, 이번 주·다음 주
    ("다음 주 수요일 저녁 6시 종강 총회", "2026-12-02", "2026-11-25", None),
    ("다음 주 수요일 저녁 6시 종강 총회", "2026-11-25", "2026-11-25", "weekday"),  # 이번 주로 계산함
    ("다음 주 수요일 저녁 6시 종강 총회", "2026-12-03", "2026-11-25", "weekday"),  # 목요일
    ("이번 주 금요일까지 주제 제출", "2026-11-27", "2026-11-26", None),
    ("이번 주 금요일까지 주제 제출", "2026-12-04", "2026-11-26", "weekday"),
    ("금요일 오후 3시 세미나", "2026-11-27", TODAY, None),
    ("금요일 오후 3시 세미나", "2026-11-28", TODAY, "weekday"),
    ("11/30(월) 15시 특강", "2026-11-30", TODAY, None),
    ("11/30(월) 15시 특강", "2026-12-01", TODAY, "weekday"),
    # 상대 날짜: 오늘·내일·모레
    ("내일 오후 3시에 팀 회의", "2026-11-24", TODAY, None),
    ("내일 오후 3시에 팀 회의", "2026-11-25", TODAY, "relative"),
    ("내일 화요일에 팀 회의", "2026-11-24", TODAY, None),
    ("내일 화요일에 팀 회의", "2026-12-01", TODAY, "relative"),
    ("모레(수) 팀 회의", "2026-12-02", TODAY, "relative"),
    ("모레 낮 12시 멘토링 첫 모임", "2026-11-25", TODAY, None),
    ("오늘 자정까지 설문 제출", "2026-11-24", TODAY, "relative"),
    # 검산할 수 없는 표현은 그대로 둔다
    ("내일배움카드 설명회는 다음 달 첫 화요일", "2026-12-01", TODAY, None),
    ("오늘 안내드린 행사는 다음 달 5일입니다", "2026-12-05", TODAY, None),
    ("이달 말까지 회비 납부", "2026-11-30", TODAY, None),
])
def test_meaning_check_recalculates_the_date(notice, day, today, reason):
    assert meaning(notice, day, today) == reason


@pytest.mark.parametrize("cases_file", ["cases.jsonl", "cases_v2.jsonl"])
def test_eval_answers_pass_the_checks(cases_file):
    """평가 세트의 정답이 검사에서 버려지면 검사가 잘못된 것이다."""
    cases = Path(__file__).with_name("eval") / cases_file
    for line in cases.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        masked = core.scrub(case["text"])
        raw = {"events": [{"title": "일정", "date": e["date"], "start": e["start"], "end": e["end"],
                           "place": None, "evidence": masked} for e in case["expected"]]}
        events, dropped = core.clean_events(raw, masked, case["today"])
        assert dropped == {}, case["id"]
        assert [e["date"] for e in events] == [e["date"] for e in case["expected"]], case["id"]


# ---------- 개인정보 마스킹 ----------
@pytest.mark.parametrize("text,hidden,label", [
    ("문의 010-1234-5678", "010-1234-5678", "[전화]"),
    ("문의 02)123-4567", "123-4567", "[전화]"),
    ("대표번호 1588-1234", "1588-1234", "[전화]"),
    ("대표번호 1544-1234", "1544-1234", "[전화]"),
    ("메일 someone@example.com 으로", "someone@example.com", "[메일]"),
    ("메일 20261203@example.com 으로", "20261203", "[메일]"),
    ("신청 https://example.com/apply?id=3", "example.com", "[링크]"),
    ("신청 20261203.example.com/apply", "20261203", "[링크]"),
    ("계좌 110-123-456789 입금", "110-123-456789", "[번호]"),
    ("학번 20261234 제출", "20261234", "[번호]"),
    ("학번 2293081 제출", "2293081", "[번호]"),
    ("계좌 2026120312345 입금", "2026120312345", "[번호]"),
])
def test_scrub_hides_personal_info(text, hidden, label):
    out = core.scrub(text)
    assert hidden not in out and label in out


@pytest.mark.parametrize("text", [
    "2026-12-11까지 제출, 12월 3일(목) 14:00~16:00 공학관 301호",
    "일시: 20261203 14시",                 # 구분자 없는 8자리 날짜
    "기간: 20261203-20261205",             # 8자리 날짜 범위
    "기간: 2026.12.03 ~ 2026.12.05",
    "12.03 1500-1700 공학관",              # 콜론 없는 시간 범위 (앞의 03과 붙어 전화번호처럼 보인다)
    "12/03 1500-1700 공학관",
    "11.27.fri 19:00 동아리방",            # 링크처럼 보이는 날짜
    "11/30(월) 15시~17시, 12월 4일 오후 2시",
    "２０２６년 １２월 ３일 １４：００",      # 전각 숫자 (반각으로 바뀌는 것만 허용)
])
def test_scrub_keeps_dates_and_times(text):
    assert core.scrub(text) == unicodedata.normalize("NFKC", text)


@pytest.mark.parametrize("cases_file", ["cases.jsonl", "cases_v2.jsonl"])
def test_scrub_keeps_the_dates_and_times_of_eval_notices(cases_file):
    """평가 세트 공지에 숫자로 적힌 정답 날짜와 시각은 마스킹 뒤에도 남아 있어야 한다."""
    cases = Path(__file__).with_name("eval") / cases_file
    for line in cases.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        masked = core.scrub(case["text"])
        for event in case["expected"]:
            day = str(int(event["date"][8:]))
            if day in re.findall(r"\d+", case["text"]):  # 날짜가 숫자로 적힌 공지
                assert day in re.findall(r"\d+", masked), case["id"]
            for clock in (event["start"], event["end"]):
                if clock and clock in case["text"]:
                    assert clock in masked, case["id"]


# ---------- 모델 호출 (Bedrock Converse) ----------
def converse_reply(content, stop="tool_use"):
    return {"output": {"message": {"role": "assistant", "content": content}}, "stopReason": stop,
            "usage": {"inputTokens": 500, "outputTokens": 80, "totalTokens": 580},
            "metrics": {"latencyMs": 900}}


def test_reply_through_the_tool_is_read():
    reply = converse_reply([{"text": "<thinking>일정 하나</thinking>"},
                            {"toolUse": {"toolUseId": "t1", "name": llm.TOOL_NAME, "input": GOOD}}])
    data, usage = llm.read_response(reply)
    assert data == GOOD and usage == {"input_tokens": 500, "output_tokens": 80}


def test_reply_written_as_text_is_still_read():
    text = "\n".join(["```json", json.dumps(GOOD, ensure_ascii=False), "```"])
    assert llm.read_response(converse_reply([{"text": text}], stop="end_turn"))[0] == GOOD


@pytest.mark.parametrize("content,stop,kind", [
    ([{"text": "일정을 찾지 못했습니다."}], "end_turn", "model_format"),
    ([], "max_tokens", "model_format"),
    ([], "content_filtered", "model_error"),
])
def test_unusable_reply_is_an_error(content, stop, kind):
    with pytest.raises(llm.ModelError) as error:
        llm.read_response(converse_reply(content, stop))
    assert error.value.kind == kind


def test_event_without_optional_fields_passes_the_format_check():
    """Nova는 공지에 없는 시각·장소를 아예 빼고 보낸다."""
    event = core.check_format({"title": "회비 입금 마감", "date": "2026-11-27", "evidence": "11월 27일까지"})
    assert event["start"] is None and event["end"] is None and event["place"] is None
    assert core.check_format({"title": "회의", "date": "2026-11-27", "place": "null", "evidence": "x"})["place"] is None


def bedrock_client():
    boto3 = pytest.importorskip("boto3")
    return boto3.client("bedrock-runtime", region_name="ap-northeast-2",
                        aws_access_key_id="test", aws_secret_access_key="test")


def test_request_to_bedrock_has_the_right_shape(monkeypatch):
    """botocore가 가진 Converse 정의로 요청과 응답 모양을 확인한다. 실제 호출은 없다."""
    from botocore.stub import ANY, Stubber

    client = bedrock_client()
    monkeypatch.setattr(llm, "_client", client)
    reply = converse_reply([{"toolUse": {"toolUseId": "t1", "name": llm.TOOL_NAME, "input": GOOD}}])
    with Stubber(client) as stub:
        stub.add_response("converse", reply, {
            "modelId": "apac.amazon.nova-lite-v1:0", "system": [{"text": "규칙"}],
            "messages": [{"role": "user", "content": [{"text": "공지"}]}],
            "inferenceConfig": ANY,
            "toolConfig": {"tools": [{"toolSpec": {"name": llm.TOOL_NAME, "description": ANY,
                                                   "inputSchema": {"json": core.OUTPUT_SCHEMA}}}],
                           "toolChoice": {"tool": {"name": llm.TOOL_NAME}}},
        })
        data, usage = llm.call_model("규칙", "공지", "apac.amazon.nova-lite-v1:0", core.OUTPUT_SCHEMA)
    assert data == GOOD and usage["input_tokens"] == 500


def test_request_to_claude_has_no_temperature_and_no_thinking(monkeypatch):
    """Claude는 temperature를 바꾸면 거절하고, 생각이 켜져 있으면 도구 강제를 거절한다."""
    from botocore.stub import ANY, Stubber

    model = "global.anthropic.claude-haiku-5-5"
    client = bedrock_client()
    monkeypatch.setattr(llm, "_client", client)
    reply = converse_reply([{"toolUse": {"toolUseId": "t1", "name": llm.TOOL_NAME, "input": GOOD}}])
    with Stubber(client) as stub:
        stub.add_response("converse", reply, {
            "modelId": model, "system": ANY, "messages": ANY,
            "inferenceConfig": {"maxTokens": llm.MAX_TOKENS},
            "toolConfig": ANY,
            "additionalModelRequestFields": {"thinking": {"type": "disabled"}},
        })
        data, _ = llm.call_model("규칙", "공지", model, core.OUTPUT_SCHEMA)
    assert data == GOOD


def test_request_to_nova_keeps_temperature_zero():
    request = llm.build_request("규칙", "공지", "apac.amazon.nova-pro-v1:0", core.OUTPUT_SCHEMA)
    assert request["inferenceConfig"]["temperature"] == 0 and "additionalModelRequestFields" not in request


@pytest.mark.parametrize("code,kind", [("AccessDeniedException", "model_error"), ("ThrottlingException", "model_error"),
                                       ("ValidationException", "model_error"), ("ModelTimeoutException", "timeout")])
def test_bedrock_error_becomes_model_error(monkeypatch, code, kind):
    from botocore.stub import Stubber

    client = bedrock_client()
    monkeypatch.setattr(llm, "_client", client)
    with Stubber(client) as stub:
        stub.add_client_error("converse", service_error_code=code)
        with pytest.raises(llm.ModelError) as error:
            llm.call_model("규칙", "공지", "apac.amazon.nova-lite-v1:0", core.OUTPUT_SCHEMA)
    assert error.value.kind == kind and error.value.detail == code


def test_bedrock_timeout_becomes_timeout(monkeypatch):
    from botocore.exceptions import ReadTimeoutError

    class Slow:
        def converse(self, **kwargs):
            raise ReadTimeoutError(endpoint_url="https://bedrock-runtime")

    pytest.importorskip("boto3")
    monkeypatch.setattr(llm, "_client", Slow())
    with pytest.raises(llm.ModelError) as error:
        llm.call_model("규칙", "공지", "apac.amazon.nova-lite-v1:0", core.OUTPUT_SCHEMA)
    assert error.value.kind == "timeout"


# ---------- 버전 ----------
def test_model_version_has_prompt_hash_and_model_id():
    version, digest, model_id = core.model_version("global.amazon.nova-2-lite-v1:0").split(":", 2)
    assert version == core.PROMPT_VERSION and len(digest) == 12 and model_id == "global.amazon.nova-2-lite-v1:0"


# ---------- 사용자 화면 ----------
def test_page_opens_without_api_key_and_does_not_log(capsys):
    """API Gateway를 거친 요청(apiId 있음)인데 키가 없어도 화면은 열린다. 모델·저장소·로그는 쓰지 않는다."""
    handler.STORE = None  # 저장소를 만들려고 하면 TABLE_NAME이 없어 실패한다
    out = handler.lambda_handler({"httpMethod": "GET", "resource": "/", "requestContext": {"apiId": "abc"}}, None)
    assert out["statusCode"] == 200
    assert out["headers"]["Content-Type"].startswith("text/html")
    assert "공지 일정 추출" in out["body"] and "x-api-key" in out["body"]
    assert capsys.readouterr().out == ""


def test_page_has_no_secrets():
    html = handler.PAGE_PATH.read_text(encoding="utf-8")
    assert "execute-api" not in html and "amazonaws.com" not in html  # 주소·키를 박아 넣지 않고 상대 경로로 부른다
    # 요청 목록은 브라우저에만 둔다. 키는 탭(sessionStorage)에만 두고 오래 남는 저장소에 넣지 않는다
    assert 'localStorage.setItem("coldstart-key"' not in html and 'sessionStorage.setItem("coldstart-key"' in html


# ---------- 캘린더 파일 (.ics, S3) ----------
import ics  # noqa: E402

TWO = {"events": [
    {"title": "자료구조 시험", "date": "2026-11-27", "start": "10:00", "end": "11:30", "place": "상상관 B105",
     "evidence": "11월 27일 금요일 오후 7시에 학생회관 2층 동아리방에서 진행합니다."},
    {"title": "동아리 정기 회의", "date": "2026-11-27", "start": "19:00", "end": None, "place": "학생회관 2층 동아리방",
     "evidence": "11월 27일 금요일 오후 7시에 학생회관 2층 동아리방에서 진행합니다."},
]}


def test_one_ics_file_holds_every_event_of_a_request(monkeypatch):
    files = ics.MemoryFiles()
    monkeypatch.setattr(handler, "FILES", files)
    monkeypatch.setattr(handler, "call_model", lambda *a: (TWO, {}))
    status, out = post(body())
    assert status == 200 and len(out["prediction"]["events"]) == 2
    key = ics.key_for(out["request_id"])
    assert out["prediction"]["ics_url"] == f"memory://{key}"
    assert files.files[key].count("BEGIN:VEVENT") == 2
    # 다시 조회해도 내려받기 링크가 나온다
    _, again = get(out["request_id"])
    assert again["prediction"]["ics_url"] == f"memory://{key}"


def test_no_events_means_no_file(monkeypatch):
    files = ics.MemoryFiles()
    monkeypatch.setattr(handler, "FILES", files)
    monkeypatch.setattr(handler, "call_model", lambda *a: ({"events": []}, {}))
    status, out = post(body())
    assert status == 200 and out["prediction"] == {"events": [], "ics_url": None} and files.files == {}


def test_s3_failure_does_not_break_extraction(monkeypatch, capsys):
    class Broken(ics.MemoryFiles):
        def put(self, key, body):
            raise RuntimeError("s3 down")

    monkeypatch.setattr(handler, "FILES", Broken())
    status, out = post(body())
    assert status == 200 and out["prediction"]["events"] and out["prediction"]["ics_url"] is None
    log = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert log["ics_saved"] is False


def test_without_bucket_setting_no_file_is_made():
    status, out = post(body())  # ICS_BUCKET이 없는 PC 평가와 같다
    assert status == 200 and out["prediction"]["ics_url"] is None


def test_ics_text_follows_the_format():
    from datetime import datetime, timezone
    events = [
        {"title": "회의, 준비; 점검", "date": "2026-12-17", "start": "19:00", "end": None, "place": "상상관 301호",
         "evidence": "다음 주 목요일 저녁 7시 " + "아주 긴 근거 문장 " * 10},
        {"title": "보고서 마감", "date": "2026-12-21", "start": None, "end": None, "place": None, "evidence": "월요일까지"},
        {"title": "시험", "date": "2026-12-15", "start": "10:00", "end": "11:30", "place": None, "evidence": "10:00~11:30"},
    ]
    text = ics.build(events, "abc", now=datetime(2026, 12, 10, tzinfo=timezone.utc))
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")  # 줄바꿈은 모두 CRLF
    assert all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))  # 75바이트 접기
    unfolded = text.replace("\r\n ", "")
    assert "SUMMARY:회의\\, 준비\\; 점검" in unfolded
    assert "DTSTART;TZID=Asia/Seoul:20261217T190000\r\nDURATION:PT1H" in unfolded
    assert "DTSTART;VALUE=DATE:20261221\r\nDTEND;VALUE=DATE:20261222" in unfolded  # 시각 없으면 종일
    assert "DTEND;TZID=Asia/Seoul:20261215T113000" in unfolded
    assert unfolded.count("BEGIN:VEVENT") == 3 and "UID:abc-0@coldstart" in unfolded


def test_s3_link_is_signed_and_expires_in_an_hour(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-northeast-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    url = ics.S3Files("my-bucket").link("ics/abc.ics")  # 서명만 하고 AWS를 부르지 않는다
    assert url.startswith("https://my-bucket.s3.ap-northeast-2.amazonaws.com/ics/abc.ics?")
    assert "X-Amz-Expires=3600" in url and "X-Amz-Signature=" in url


# ---------- 날짜가 없는 공지 ----------
@pytest.mark.parametrize("text,expected", [
    ("./asdvlcbfkdqjsadcvxn 공학관에서 16시", False),  # 2026-12-10 화면 시험: 모델이 오늘 날짜를 채워 넣음
    ("공학관에서 16시 회의", False),
    ("11/30(월) 15시 특강", True), ("12.12 13:00 특강", True), ("내일 3시 회의", True),
    ("다음 주 금요일 마감", True), ("12월 15일 시험", True), ("이달 말까지 납부", True),
])
def test_notice_without_any_day_words(text, expected):
    assert core.has_day_words(text) is expected


def test_event_dated_today_from_a_notice_without_date_is_dropped(monkeypatch):
    text = "./asdvlcbfkdqjsadcvxn 공학관에서 16시"
    raw = {"events": [{"title": "공학관에서", "date": "2026-12-10", "start": "16:00", "place": None, "evidence": text}]}
    monkeypatch.setattr(handler, "call_model", lambda *a: (raw, {}))
    status, out = post(body(text=text, today="2026-12-10"))
    assert status == 200 and out["prediction"]["events"] == []
