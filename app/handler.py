"""Lambda 진입점.

POST /extract                 공지에서 일정을 추출한다.
GET  /requests/{request_id}   저장된 요청 상태와 결과를 다시 조회한다.
"""
import base64
import json
import os
import time
import uuid
from datetime import datetime, timezone

import core
import llm
from store import DynamoStore

MODEL_ID = os.environ.get("MODEL_ID", "claude-opus-5-5")
KEEP_DAYS = 7

FUNCTION_VERSION = None  # 요청을 처리한 Lambda 버전 (로그에 남긴다)
STORE = None  # 처음 요청 때 만든다. 시험에서는 MemoryStore로 바꿔 끼운다.
call_model = llm.call_model  # 시험에서는 가짜 함수로 바꿔 끼운다.

STATUS_BY_ERROR = {"invalid_input": 400, "not_found": 404, "in_progress": 409, "timeout": 504}


def get_store():
    global STORE
    if STORE is None:
        STORE = DynamoStore(os.environ["TABLE_NAME"])
    return STORE


def lambda_handler(event, context):
    global FUNCTION_VERSION
    FUNCTION_VERSION = getattr(context, "function_version", None)
    method = event.get("httpMethod")
    resource = event.get("resource")
    if method == "POST" and resource == "/extract":
        return extract(event)
    if method == "GET" and resource == "/requests/{request_id}":
        return lookup(event)
    return respond(404, {"error": {"type": "not_found", "message": "없는 경로입니다."}})


# ---------- POST /extract ----------
def extract(event):
    started = time.monotonic()
    version = core.model_version(MODEL_ID)
    request_id = None

    def finish(error_type=None, message=None, events=None, usage=None, dropped=0, stored=False):
        latency_ms = int((time.monotonic() - started) * 1000)
        status = "SUCCEEDED" if error_type is None else "FAILED"
        if stored:
            fields = {"status": status, "model_version": version, "latency_ms": latency_ms}
            if error_type:
                fields["error_type"] = error_type
            else:
                fields["result"] = json.dumps(events, ensure_ascii=False)
            get_store().finish(request_id, fields)
        write_log(request_id, status, version, error_type, latency_ms, usage, dropped)
        return respond(STATUS_BY_ERROR.get(error_type, 502) if error_type else 200, {
            "request_id": request_id,
            "prediction": None if error_type else {"events": events},
            "model_version": version,
            "latency_ms": latency_ms,
            "error": {"type": error_type, "message": message} if error_type else None,
        })

    # 1. 입력 검증: 틀리면 모델을 부르지 않는다
    try:
        request_id, text, today, max_events = core.validate(read_json(event))
    except core.InputError as exc:
        request_id = request_id or new_id()
        return finish("invalid_input", str(exc))
    request_id = request_id or new_id()

    # 2. 개인정보 마스킹: 모델과 저장소에는 가린 글만 간다
    masked = core.scrub(text)

    # 같은 request_id는 한 번만 처리한다
    now = datetime.now(timezone.utc)
    created = get_store().create({
        "request_id": request_id,
        "status": "RECEIVED",
        "created_at": now.isoformat(timespec="seconds"),
        "expires_at": int(now.timestamp()) + KEEP_DAYS * 86400,  # TTL
        "today": today,
        "input_masked": masked,
    })
    if not created:
        return replay(request_id, started)

    # 3. 모델 호출
    try:
        raw, usage = call_model(core.load_prompt(), core.build_user_message(masked, today, max_events),
                                MODEL_ID, core.OUTPUT_SCHEMA)
    except llm.ModelError as exc:
        messages = {"timeout": "모델 응답 시간이 초과되었습니다.", "model_format": "모델 출력 형식이 맞지 않습니다."}
        return finish(exc.kind, messages.get(exc.kind, "모델 호출에 실패했습니다."), stored=True)

    # 4. 결과 검사: 형식이 맞고 근거가 공지에 있는 일정만 남긴다
    try:
        events, dropped = core.clean_events(raw, masked, max_events)
    except core.FormatError:
        return finish("model_format", "모델 출력 형식이 맞지 않습니다.", usage=usage, stored=True)

    # 5. 기록과 응답
    return finish(events=events, usage=usage, dropped=dropped, stored=True)


def replay(request_id, started):
    """이미 처리한 request_id면 모델을 다시 부르지 않고 저장된 결과를 돌려준다."""
    item = get_store().get(request_id) or {}
    status, body = stored_view(request_id, item)
    if item.get("status") == "RECEIVED":
        status, body["error"] = 409, {"type": "in_progress", "message": "같은 request_id를 처리하는 중입니다."}
    write_log(request_id, "REPLAYED", item.get("model_version"), None, int((time.monotonic() - started) * 1000))
    return respond(status, body)


# ---------- GET /requests/{request_id} ----------
def lookup(event):
    request_id = (event.get("pathParameters") or {}).get("request_id", "")
    item = get_store().get(request_id)
    if not item:
        return respond(404, {"request_id": request_id,
                             "error": {"type": "not_found", "message": "없는 request_id입니다."}})
    _, body = stored_view(request_id, item)
    return respond(200, body)


def stored_view(request_id, item):
    error_type = item.get("error_type")
    body = {
        "request_id": request_id,
        "status": item.get("status"),
        "prediction": {"events": json.loads(item["result"])} if item.get("result") else None,
        "model_version": item.get("model_version"),
        "latency_ms": item.get("latency_ms"),
        "created_at": item.get("created_at"),
        "error": {"type": error_type, "message": "저장된 실패 기록입니다."} if error_type else None,
    }
    return (STATUS_BY_ERROR.get(error_type, 502) if error_type else 200), body


# ---------- 공통 ----------
def new_id():
    return uuid.uuid4().hex


def read_json(event):
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    try:
        return json.loads(body)
    except ValueError:
        raise core.InputError("본문이 JSON이 아닙니다.")


def write_log(request_id, status, version, error_type, latency_ms, usage=None, dropped=0):
    """요청마다 한 줄. 공지 내용은 남기지 않는다."""
    usage = usage or {}
    print(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "request_id": request_id,
        "status": status,
        "model_version": version,
        "function_version": FUNCTION_VERSION,
        "error_type": error_type,
        "latency_ms": latency_ms,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "dropped_events": dropped,
    }, ensure_ascii=False))


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=to_plain),
    }


def to_plain(value):
    # DynamoDB는 숫자를 Decimal로 돌려준다
    return int(value) if value == int(value) else float(value)
