"""공지 → 일정 추출의 순수 로직.

입력 검증, 개인정보 마스킹, 모델에 보낼 글 만들기, 모델 결과 검사를 한다.
AWS나 모델 API를 부르지 않으므로 로컬에서 그대로 시험할 수 있다.
"""
import hashlib
import re
import unicodedata
from datetime import date
from pathlib import Path

PROMPT_VERSION = "extract-v1"
PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt"
MAX_TEXT = 1500
MAX_EVENTS = 5


class InputError(Exception):
    """요청이 계약에 맞지 않을 때 (HTTP 400)."""


class FormatError(Exception):
    """모델 출력이 약속한 형식이 아닐 때 (HTTP 502)."""


# ---------- 프롬프트와 버전 ----------
def load_prompt():
    # 줄바꿈을 맞춰 두어야 Windows와 Lambda에서 같은 해시가 나온다.
    return PROMPT_PATH.read_text(encoding="utf-8").replace("\r\n", "\n").strip()


def model_version(model_id):
    """프롬프트 버전 + 프롬프트 sha256 앞 12자리 + 모델 ID."""
    digest = hashlib.sha256(load_prompt().encode("utf-8")).hexdigest()[:12]
    return f"{PROMPT_VERSION}:{digest}:{model_id}"


# ---------- 1. 입력 검증 ----------
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate(body):
    """요청 본문을 확인하고 (request_id 또는 None, text, today, max_events)를 돌려준다."""
    if not isinstance(body, dict):
        raise InputError("본문은 JSON 객체여야 합니다.")

    request_id = body.get("request_id")
    if request_id is not None and not (isinstance(request_id, str) and _REQUEST_ID.match(request_id)):
        raise InputError("request_id는 영문·숫자·-·_ 64자 이하여야 합니다.")

    data = body.get("input")
    if not isinstance(data, dict):
        raise InputError("input이 필요합니다.")

    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise InputError("input.text(공지 글)가 비어 있습니다.")
    if len(text) > MAX_TEXT:
        raise InputError(f"input.text는 {MAX_TEXT}자 이하여야 합니다.")

    today = data.get("today")
    if not isinstance(today, str) or not _DATE.match(today) or not _is_date(today):
        raise InputError("input.today는 YYYY-MM-DD 형식의 날짜여야 합니다.")

    options = body.get("options") or {}
    if not isinstance(options, dict):
        raise InputError("options는 JSON 객체여야 합니다.")
    max_events = options.get("max_events", MAX_EVENTS)
    if isinstance(max_events, bool) or not isinstance(max_events, int) or not 1 <= max_events <= MAX_EVENTS:
        raise InputError(f"options.max_events는 1~{MAX_EVENTS}의 정수여야 합니다.")

    return request_id, text, today, max_events


def _is_date(value):
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


# ---------- 2. 개인정보 마스킹 ----------
_A = re.ASCII
_SCRUB_RULES = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _A), "[메일]"),
    (re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE), "[링크]"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?", re.IGNORECASE | _A), "[링크]"),
    (re.compile(r"\+?82[-.\s]?\(?0?1\d\)?[-.\s]?\d{3,4}[-.\s]?\d{4}", _A), "[전화]"),
    (re.compile(r"(?<![\d-])\(?0\d{1,2}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])", _A), "[전화]"),
    (re.compile(r"(?<![\d-])1[5-9]\d{2}-\d{4}(?![\d-])", _A), "[전화]"),
]
_DASHED_NUMBER = re.compile(r"\d+(?:-\d+){1,4}", _A)
_LONG_NUMBER = re.compile(r"(?<!\d)\d{7,}(?!\d)", _A)
_SPACES = re.compile(r"[ \t]+")


def scrub(text):
    """전화번호·메일·링크·긴 번호(계좌, 학번)를 가린다. 일정 추출에는 필요 없는 정보다."""
    out = unicodedata.normalize("NFKC", text)  # 전각 숫자·문자도 같게 본다
    for pattern, label in _SCRUB_RULES:
        out = pattern.sub(label, out)
    # 하이픈으로 이은 번호 중 숫자가 9자리 이상이면 계좌번호로 본다 (날짜 2026-11-10은 8자리라 남는다)
    out = _DASHED_NUMBER.sub(lambda m: "[번호]" if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), out)
    out = _LONG_NUMBER.sub("[번호]", out)
    return _SPACES.sub(" ", out).strip()


# ---------- 3. 모델에 보낼 글 ----------
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "date": {"type": "string"},
                    "start": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "end": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "place": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "evidence": {"type": "string"},
                },
                "required": ["title", "date", "start", "end", "place", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["events"],
    "additionalProperties": False,
}


def build_user_message(masked_text, today, max_events):
    return f"오늘 날짜: {today}\n최대 일정 수: {max_events}\n<notice>\n{masked_text}\n</notice>"


# ---------- 4. 결과 검사 ----------
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_LINK = re.compile(r"https?://|www\.|\[링크\]", re.IGNORECASE)
_WS = re.compile(r"\s+")


def _squash(value, limit=None):
    if not isinstance(value, str):
        return ""
    out = _WS.sub(" ", value).strip()
    return out[:limit] if limit else out


def clean_events(raw, masked_text, max_events=MAX_EVENTS):
    """모델 출력에서 형식이 맞고 근거가 공지 안에 있는 일정만 남긴다.

    돌려주는 값: (일정 목록, 버린 개수)
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("events"), list):
        raise FormatError("events 목록이 없습니다.")

    source = _squash(masked_text)
    events = []
    dropped = 0
    for item in raw["events"]:
        if not isinstance(item, dict):
            dropped += 1
            continue
        title = _squash(item.get("title"), 30)
        day = item.get("date")
        evidence = _squash(item.get("evidence"))
        valid = (
            title
            and not _LINK.search(title)
            and isinstance(day, str) and _DATE.match(day) and _is_date(day)
            and evidence and evidence in source  # 근거 문장이 공지에 그대로 있어야 한다
        )
        if not valid:
            dropped += 1
            continue
        start = item.get("start") if isinstance(item.get("start"), str) and _TIME.match(item["start"]) else None
        end = item.get("end") if isinstance(item.get("end"), str) and _TIME.match(item["end"]) else None
        if not start or (end and end <= start):
            end = None
        place = _squash(item.get("place"), 30)
        events.append({
            "title": title,
            "date": day,
            "start": start,
            "end": end,
            "place": place if place and not _LINK.search(place) else None,
            "evidence": evidence[:120],
        })

    events.sort(key=lambda e: e["date"] + (e["start"] or ""))
    return events[:max_events], dropped
