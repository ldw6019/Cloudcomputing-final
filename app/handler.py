"""Lambda 진입점.

GET  /                        사용자 화면(HTML). API 키 없이 열린다. 화면이 부르는 API에는 키가 필요하다.
POST /extract                 공지에서 일정을 추출한다.
GET  /requests/{request_id}   저장된 요청 상태와 결과를 다시 조회한다.
"""
import base64
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import core
import ics
import llm
from store import DynamoStore

MODEL_ID = os.environ.get("MODEL_ID", "global.amazon.nova-2-lite-v1:0")
KEEP_DAYS = 7

FUNCTION_VERSION = None  # 요청을 처리한 Lambda 버전 (로그에 남긴다)
STORE = None  # 처음 요청 때 만든다. 시험에서는 MemoryStore로 바꿔 끼운다.
FILES = None  # 캘린더 파일(.ics)을 둘 S3. ICS_BUCKET이 없으면(PC 평가 등) 파일을 만들지 않는다.
call_model = llm.call_model  # 시험에서는 가짜 함수로 바꿔 끼운다.

PAGE_PATH = Path(__file__).parent / "web" / "index.html"

STATUS_BY_ERROR = {"invalid_input": 400, "not_found": 404, "in_progress": 409, "timeout": 504}


def get_store():
    global STORE
    if STORE is None:
        STORE = DynamoStore(os.environ["TABLE_NAME"])
    return STORE


def get_files():
    global FILES
    if FILES is None and os.environ.get("ICS_BUCKET"):
        FILES = ics.S3Files(os.environ["ICS_BUCKET"])
    return FILES


def save_ics(request_id, events):
    """일정이 있으면 .ics를 S3에 둔다. 실패해도 추출 결과는 그대로 돌려준다. (key, 저장 여부)"""
    files = get_files()
    if not events or files is None:
        return None, None
    key = ics.key_for(request_id)
    try:
        files.put(key, ics.build(events, request_id))
        return key, True
    except Exception:  # noqa: BLE001  S3 오류가 일정 추출을 망치지 않게 한다
        return None, False


def ics_link(key):
    files = get_files()
    return files.link(key) if key and files is not None else None


def lambda_handler(event, context):
    global FUNCTION_VERSION
    FUNCTION_VERSION = getattr(context, "function_version", None)
    method = event.get("httpMethod")
    resource = event.get("resource")
    if method == "GET" and resource == "/":
        return page()
    request_context = event.get("requestContext") or {}
    if request_context.get("apiId") and not caller_of(event):
        request_id = new_id()
        version = core.model_version(MODEL_ID)
        write_log(request_id, "REJECTED", version, "invalid_api_key", 0, method=method, http_status=403)
        return error_response(403, request_id, version, 0, "invalid_api_key", "API 키를 확인할 수 없습니다.")
    if method == "POST" and resource == "/extract":
        return extract(event)
    if method == "GET" and resource == "/requests/{request_id}":
        return lookup(event)
    request_id = new_id()
    version = core.model_version(MODEL_ID)
    write_log(request_id, "REJECTED", version, "not_found", 0, method=method, http_status=404)
    return error_response(404, request_id, version, 0, "not_found", "없는 경로입니다.")


# ---------- GET / ----------
def page():
    """사용자 화면. 정적인 HTML이라 모델·저장소를 부르지 않고 로그도 남기지 않는다."""
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
        "body": PAGE_PATH.read_text(encoding="utf-8"),
    }


# ---------- POST /extract ----------
def extract(event):
    started = time.monotonic()
    version = core.model_version(MODEL_ID)
    request_id = None

    def finish(error_type=None, message=None, events=None, usage=None, dropped=None, stored=False, detail=None):
        ics_key, ics_saved = (None, None) if error_type or not stored else save_ics(request_id, events)
        latency_ms = int((time.monotonic() - started) * 1000)
        status = "SUCCEEDED" if error_type is None else "FAILED"
        if stored:
            fields = {"status": status, "model_version": version, "latency_ms": latency_ms}
            if error_type:
                fields["error_type"] = error_type
            else:
                fields["result"] = json.dumps(events, ensure_ascii=False)
                if ics_key:
                    fields["ics_key"] = ics_key
            get_store().finish(request_id, fields)
        http_status = STATUS_BY_ERROR.get(error_type, 502) if error_type else 200
        write_log(request_id, status, version, error_type, latency_ms, usage, dropped, detail,
                  method="POST", http_status=http_status, ics_saved=ics_saved)
        return respond(http_status, {
            "request_id": request_id,
            "prediction": None if error_type else {"events": events, "ics_url": ics_link(ics_key)},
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

    # 같은 request_id는 한 번만 처리한다. 기록에는 요청한 API 키의 ID를 주인으로 남긴다.
    now = datetime.now(timezone.utc)
    record = {
        "request_id": request_id,
        "status": "RECEIVED",
        "created_at": now.isoformat(timespec="seconds"),
        "expires_at": int(now.timestamp()) + KEEP_DAYS * 86400,  # TTL
        "today": today,
        "input_masked": masked,
    }
    owner = caller_of(event)
    if owner:
        record["owner"] = owner
    if not get_store().create(record):
        return replay(request_id, started, owner)

    # 3. 모델 호출
    try:
        raw, usage = call_model(core.load_prompt(), core.build_user_message(masked, today, max_events),
                                MODEL_ID, core.OUTPUT_SCHEMA)
    except llm.ModelError as exc:
        messages = {"timeout": "모델 응답 시간이 초과되었습니다.", "model_format": "모델 출력 형식이 맞지 않습니다."}
        return finish(exc.kind, messages.get(exc.kind, "모델 호출에 실패했습니다."), stored=True, detail=exc.detail)

    # 4. 결과 검사: 형식 검증과 의미 검증(근거 문장, 날짜 검산)을 통과한 일정만 남긴다
    try:
        events, dropped = core.clean_events(raw, masked, today, max_events)
    except core.FormatError:
        return finish("model_format", "모델 출력 형식이 맞지 않습니다.", usage=usage, stored=True)

    # 5. 기록과 응답
    return finish(events=events, usage=usage, dropped=dropped, stored=True)


def replay(request_id, started, caller):
    """이미 처리한 request_id면 모델을 다시 부르지 않고 저장된 결과를 돌려준다."""
    item = get_store().get(request_id)
    latency_ms = int((time.monotonic() - started) * 1000)
    if not item:
        write_log(request_id, "REJECTED", None, "in_progress", latency_ms, method="POST", http_status=409)
        return error_response(409, request_id, None, latency_ms, "in_progress", "요청 상태가 바뀌었습니다. 다시 시도해 주세요.")
    if not owns(item, caller):
        write_log(request_id, "REJECTED", None, "conflict", latency_ms, method="POST", http_status=409)
        return error_response(409, request_id, None, latency_ms, "conflict", "다른 API 키가 이미 쓴 request_id입니다.")
    status, body = stored_view(request_id, item)
    if item.get("status") == "RECEIVED":
        status, body["error"] = 409, {"type": "in_progress", "message": "같은 request_id를 처리하는 중입니다."}
    error_type = body["error"]["type"] if body["error"] else None
    write_log(request_id, "REPLAYED", item.get("model_version"), error_type, latency_ms,
              method="POST", http_status=status)
    return respond(status, body)


# ---------- GET /requests/{request_id} ----------
def lookup(event):
    started = time.monotonic()
    request_id = (event.get("pathParameters") or {}).get("request_id", "")
    if core.valid_request_id(request_id):
        item = get_store().get(request_id)
    else:
        request_id, item = new_id(), None
    latency_ms = int((time.monotonic() - started) * 1000)
    # 다른 API 키가 만든 기록은 없는 것과 똑같이 답한다 (있는지조차 알려 주지 않는다)
    if not item or not owns(item, caller_of(event)):
        write_log(request_id, "REJECTED", None, "not_found", latency_ms, method="GET", http_status=404)
        return error_response(404, request_id, None, latency_ms, "not_found", "없는 request_id입니다.")
    _, body = stored_view(request_id, item)
    write_log(request_id, "LOOKED_UP", item.get("model_version"), None, latency_ms, method="GET", http_status=200)
    return respond(200, body)


def stored_view(request_id, item):
    error_type = item.get("error_type")
    body = {
        "request_id": request_id,
        "status": item.get("status"),
        "prediction": {"events": json.loads(item["result"]), "ics_url": ics_link(item.get("ics_key"))}
        if item.get("result") else None,
        "model_version": item.get("model_version"),
        "latency_ms": item.get("latency_ms"),
        "created_at": item.get("created_at"),
        "error": {"type": error_type, "message": "저장된 실패 기록입니다."} if error_type else None,
    }
    return (STATUS_BY_ERROR.get(error_type, 502) if error_type else 200), body


# ---------- 공통 ----------
def caller_of(event):
    """요청에 쓰인 API 키의 ID. API Gateway가 붙여 주는 식별자이고 키 값 자체는 아니다."""
    return ((event.get("requestContext") or {}).get("identity") or {}).get("apiKeyId")


def owns(item, caller):
    """기록을 만든 API 키와 지금 요청한 API 키가 같은가."""
    return item.get("owner") == caller


def new_id():
    return uuid.uuid4().hex


def read_json(event):
    body = event.get("body") or ""
    try:
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body, validate=True).decode("utf-8")
        return json.loads(body)
    except ValueError:
        raise core.InputError("본문이 JSON이 아닙니다.")


def write_log(request_id, status, version, error_type, latency_ms, usage=None, dropped=None, detail=None,
              *, method, http_status, ics_saved=None):
    """요청마다 한 줄. 공지 내용은 남기지 않는다."""
    usage = usage or {}
    dropped = dropped or {}
    print(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "request_id": request_id,
        "method": method,
        "http_status": http_status,
        "status": status,
        "model_version": version,
        "function_version": FUNCTION_VERSION,
        "error_type": error_type,
        "error_detail": detail,  # 모델 호출이 실패한 까닭 (예: AccessDeniedException). 응답에는 넣지 않는다
        "latency_ms": latency_ms,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "dropped_events": sum(dropped.values()),  # 결과 검사에서 버린 일정 수
        "dropped_reasons": dropped,  # 이유별 개수: format(형식), evidence·date_range·date_mismatch·weekday·relative(의미)
        "ics_saved": ics_saved,  # 캘린더 파일을 S3에 저장했는가 (일정이 없거나 저장소가 없으면 null)
    }, ensure_ascii=False))


def error_response(status, request_id, version, latency_ms, error_type, message):
    return respond(status, {
        "request_id": request_id,
        "prediction": None,
        "model_version": version,
        "latency_ms": latency_ms,
        "error": {"type": error_type, "message": message},
    })


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=to_plain),
    }


def to_plain(value):
    # DynamoDB는 숫자를 Decimal로 돌려준다
    return int(value) if value == int(value) else float(value)
