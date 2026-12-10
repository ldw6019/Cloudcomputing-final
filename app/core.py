"""공지 → 일정 추출의 순수 로직.

입력 검증, 개인정보 마스킹, 모델에 보낼 글 만들기, 모델 결과 검사(형식 검증과 의미 검증)를 한다.
AWS나 모델 API를 부르지 않으므로 로컬에서 그대로 시험할 수 있다.
"""
import hashlib
import os
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path

# v2: 달력을 준다. v3: 말로 적힌 시각을 HH:MM으로. v4: 공지 속 지시 무시, 장소는 글자 그대로 복사 (Nova Lite에서는 출력이 깨져 쓰지 않는다).
# 배포본은 기본값을 쓴다. PC에서 다른 프롬프트를 시험할 때만 환경변수 PROMPT_VERSION으로 바꾼다.
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "extract-v4")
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


def valid_request_id(value):
    return isinstance(value, str) and _REQUEST_ID.fullmatch(value) is not None


def validate(body):
    """요청 본문을 확인하고 (request_id 또는 None, text, today, max_events)를 돌려준다."""
    if not isinstance(body, dict):
        raise InputError("본문은 JSON 객체여야 합니다.")

    request_id = body.get("request_id")
    if request_id is not None and not valid_request_id(request_id):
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
_CONTACT_RULES = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _A), "[메일]"),
    (re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE), "[링크]"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?", re.IGNORECASE | _A), "[링크]"),
]
_PHONE_RULES = [
    (re.compile(r"\+?82[-.\s]?\(?0?1\d\)?[-.\s]?\d{3,4}[-.\s]?\d{4}", _A), "[전화]"),
    (re.compile(r"(?<![\d-])\(?0\d{1,2}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])", _A), "[전화]"),
    (re.compile(r"(?<![\d-])1[5-9]\d{2}-\d{4}(?![\d-])", _A), "[전화]"),
]
_DASHED_NUMBER = re.compile(r"\d+(?:-\d+){1,4}", _A)
_LONG_NUMBER = re.compile(r"(?<!\d)\d{7,}(?!\d)", _A)
_SPACES = re.compile(r"[ \t]+")

# 번호 규칙이 지우면 안 되는 날짜·시각 표기. 가리기 전에 빼 두었다가 끝나고 되돌린다.
_DAY = r"(?:19|20)\d{2}[-./]?\d{2}[-./]?\d{2}"
_KEEP_DATE = re.compile(rf"(?<![\d-]){_DAY}(?:\s?[-~]\s?{_DAY})?(?!\d|-\d)", _A)  # 20261203, 2026.12.03, 20261203-20261205
_KEEP_TIME = re.compile(r"(?<![\d-])(\d{4})-(\d{4})(?![\d-])", _A)  # 1500-1700
_ONE_DAY = re.compile(_DAY, _A)
_HHMM = re.compile(r"^([01]\d|2[0-3])[0-5]\d$")
_NUMERIC_DOTS = re.compile(r"^[\d.]+\.[a-z]+$", re.IGNORECASE)  # 11.27.fri 같은 표기는 링크가 아니다
_PRIVATE_USE = re.compile(r"[-]")


def _is_schedule_date(match):
    """8자리 숫자가 실제 달력 날짜일 때만 날짜로 본다 (학번·계좌번호와 구분)."""
    for part in _ONE_DAY.findall(match.group()):
        digits = re.sub(r"\D", "", part)
        if not _is_date(f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"):
            return False
    return True


def _is_schedule_time(match):
    """1500-1700처럼 앞뒤가 모두 시각이고 뒤가 더 늦을 때만 시간 범위로 본다 (1588-1234는 전화)."""
    start, end = match.groups()
    return bool(_HHMM.match(start) and _HHMM.match(end) and start < end)


def scrub(text):
    """전화번호·메일·링크·긴 번호(계좌, 학번)를 가린다. 날짜와 시각 표기는 남긴다."""
    out = unicodedata.normalize("NFKC", text)  # 전각 숫자·문자도 같게 본다
    out = _PRIVATE_USE.sub("", out)  # 아래에서 자리표시로 쓰는 문자

    # 이메일과 링크 안의 날짜처럼 보이는 숫자도 연락처의 일부로 함께 가린다.
    for pattern, label in _CONTACT_RULES:
        out = pattern.sub(lambda m, label=label: m.group() if _NUMERIC_DOTS.match(m.group()) else label, out)

    kept = []

    def keep(check):
        def replace(match):
            if not check(match):
                return match.group()
            kept.append(match.group())
            return chr(0xE000 + len(kept) - 1)
        return replace

    out = _KEEP_DATE.sub(keep(_is_schedule_date), out)
    out = _KEEP_TIME.sub(keep(_is_schedule_time), out)

    for pattern, label in _PHONE_RULES:
        out = pattern.sub(label, out)
    # 하이픈으로 이은 번호 중 숫자가 9자리 이상이면 계좌번호로 본다
    out = _DASHED_NUMBER.sub(lambda m: "[번호]" if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), out)
    out = _LONG_NUMBER.sub("[번호]", out)

    for index, token in enumerate(kept):
        out = out.replace(chr(0xE000 + index), token)
    return _SPACES.sub(" ", out).strip()


# ---------- 3. 모델에 보낼 글 ----------
# Nova는 JSON 스키마의 일부(type, properties, required)만 받으므로 그 범위로만 쓴다.
# 스키마는 모양을 안내할 뿐이고, 실제 확인은 아래 4번(형식 검증)이 한다.
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "무엇을 하는지 15자 안팎"},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                    "start": {"type": "string", "description": "시작 시각. 24시간 형식 HH:MM"},
                    "end": {"type": "string", "description": "끝 시각. 24시간 형식 HH:MM"},
                    "place": {"type": "string", "description": "공지에 적힌 장소"},
                    "evidence": {"type": "string", "description": "근거가 된 구절을 공지에서 글자 그대로"},
                },
                "required": ["title", "date", "evidence"],
            },
        }
    },
    "required": ["events"],
}


def calendar_lines(today):
    """오늘·내일·모레와 3주치 날짜를 요일과 함께 적는다.

    모델은 날짜 계산을 자주 틀린다(extract-v1 실측). 계산을 시키지 않고 표에서 찾게 한다.
    """
    base = date.fromisoformat(today)
    monday = base - timedelta(days=base.weekday())

    def show(day):
        return f"{day.isoformat()}({_WEEKDAYS[day.weekday()]})"

    lines = ["- " + ", ".join(f"{name} {show(base + timedelta(days=i))}" for i, name in enumerate(("오늘", "내일", "모레")))]
    for i, name in enumerate(("이번 주", "다음 주", "다다음 주")):
        start = monday + timedelta(days=7 * i)
        lines.append(f"- {name}: " + ", ".join(show(start + timedelta(days=k)) for k in range(7)))
    return "\n".join(lines)


def build_user_message(masked_text, today, max_events):
    weekday = _WEEKDAYS[date.fromisoformat(today).weekday()]
    return (f"오늘 날짜: {today} ({weekday}요일)\n최대 일정 수: {max_events}\n"
            f"달력\n{calendar_lines(today)}\n<notice>\n{masked_text}\n</notice>")


# ---------- 4. 결과 검사 ----------
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_LINK = re.compile(r"https?://|www\.|\[링크\]", re.IGNORECASE)
_WS = re.compile(r"\s+")


def _squash(value, limit=None):
    if not isinstance(value, str):
        return ""
    out = _WS.sub(" ", value).strip()
    return out[:limit] if limit else out


def clean_events(raw, masked_text, today, max_events=MAX_EVENTS):
    """모델 출력을 두 단계로 검사해 통과한 일정만 남긴다.

    형식 검증: 값의 모양이 약속과 같은가 (check_format)
    의미 검증: 값이 공지 내용, 오늘 날짜와 맞는가 (check_meaning)

    돌려주는 값: (일정 목록, {버린 이유: 개수})
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("events"), list):
        raise FormatError("events 목록이 없습니다.")

    source = _squash(masked_text)
    base = date.fromisoformat(today)
    events = []
    dropped = {}
    for item in raw["events"]:
        event = check_format(item)
        reason = "format" if event is None else check_meaning(event, source, base)
        if reason:
            dropped[reason] = dropped.get(reason, 0) + 1
            continue
        event["evidence"] = event["evidence"][:120]
        events.append(event)

    events.sort(key=lambda e: e["date"] + (e["start"] or ""))
    return events[:max_events], dropped


def check_format(item):
    """형식 검증. 통과하면 정리한 일정, 아니면 None.

    제목과 근거가 있고 date가 실제 달력 날짜여야 한다. 시각·장소는 모양이 틀리면 null로 바꾼다.
    """
    if not isinstance(item, dict):
        return None
    title = _squash(item.get("title"), 30)
    day = item.get("date")
    evidence = _squash(item.get("evidence"))
    if not title or _LINK.search(title) or not evidence:
        return None
    if not (isinstance(day, str) and _DATE.match(day) and _is_date(day)):
        return None
    start = item.get("start") if isinstance(item.get("start"), str) and _TIME.match(item["start"]) else None
    end = item.get("end") if isinstance(item.get("end"), str) and _TIME.match(item["end"]) else None
    if not start or (end and end <= start):
        end = None
    place = _squash(item.get("place"), 30)
    if place.lower() in ("null", "none", "없음"):  # "없다"를 글자로 적어 보낸 경우
        place = ""
    return {
        "title": title,
        "date": day,
        "start": start,
        "end": end,
        "place": place if place and not _LINK.search(place) else None,
        "evidence": evidence,
    }


_FULL_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})[-./]?(\d{2})[-./]?(\d{2})(?!\d)", _A)
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)", _A)
_MONTH = re.compile(r"(?<!\d)(\d{1,2})\s*월(?!요일)", _A)
_DAY_OF_MONTH = re.compile(r"(?<!\d)(\d{1,2})\s*일", _A)
_WEEKDAY = re.compile(r"([월화수목금토일])요일|\(([월화수목금토일])\)")
_THIS_WEEK = re.compile(r"이번\s*주(?!제)")
_NEXT_WEEK = re.compile(r"(?<!다)다음\s*주(?!제)")
_OFFSET_WORDS = [(re.compile(r"오늘(?!날)|금일"), 0), (re.compile(r"(?<!안)내일(?!배움|채움)|명일"), 1),
                 (re.compile(r"모레"), 2)]
_WEEKDAYS = "월화수목금토일"
_SLASH_DATE = re.compile(r"(?<![\d:])(1[0-2]|0?[1-9])\s*[/.]\s*(3[01]|[12]\d|0?[1-9])(?![\d:])", _A)  # 11/30, 12.12
_OTHER_DAY_WORDS = re.compile(r"이번\s*주|다음\s*주|다음\s*달|이번\s*달|이달|월말|연말|주말|글피")


def has_day_words(text):
    """공지에 날짜를 알 수 있는 말이 하나라도 있는가 (숫자 날짜, 월·일, 요일, 오늘·내일·모레, 이번 주 등)."""
    patterns = [_FULL_DATE, _DAY_OF_MONTH, _WEEKDAY, _SLASH_DATE, _OTHER_DAY_WORDS] + [p for p, _ in _OFFSET_WORDS]
    return any(p.search(text) for p in patterns)
PAST_SLACK_DAYS = 31    # 이미 시작한 행사는 남기되, 연도를 한 해 앞으로 잘못 잡은 것은 걸러낸다
FUTURE_LIMIT_DAYS = 366


def check_meaning(event, source, base):
    """의미 검증. 문제가 없으면 None, 있으면 버린 이유.

    모델이 계산한 날짜를 코드로 다시 계산해 본다 (검산). 코드로 계산할 수 있는 표현만 본다.
    evidence        근거 문장이 공지에 그대로 없다
    no_date         공지 어디에도 날짜를 알 수 있는 말이 없는데 날짜를 냈다 (오늘 날짜로 채워 넣는 경우)
    date_range      오늘보다 한 달 넘게 앞이거나 1년 넘게 뒤다 (연도를 잘못 잡음)
    date_mismatch   근거에 "12월 3일"처럼 날짜가 적혀 있는데 월·일이 다르다
    weekday         근거의 요일, "이번 주"·"다음 주"와 날짜가 맞지 않는다
    relative        근거의 "오늘"·"내일"·"모레"와 날짜가 맞지 않는다
    """
    evidence = event["evidence"]
    day = date.fromisoformat(event["date"])
    if evidence not in source:
        return "evidence"
    if not has_day_words(source):
        return "no_date"

    # 연도: 근거에 그 연도가 적혀 있지 않으면 오늘 기준 1년 안이어야 한다
    gap = (day - base).days
    written_years = {int(y) for y in _YEAR.findall(evidence)}
    if gap < -PAST_SLACK_DAYS or (gap > FUTURE_LIMIT_DAYS and day.year not in written_years):
        return "date_range"

    # 연·월·일이 함께 적혔다면 셋을 비교하고, 연도 없는 표기는 월·일을 비교한다.
    months = {int(m) for m in _MONTH.findall(evidence)}
    days = {int(d) for d in _DAY_OF_MONTH.findall(evidence)}
    written = {(int(y), int(m), int(d)) for y, m, d in _FULL_DATE.findall(evidence)}
    if written or (months and days):
        if (day.year, day.month, day.day) in written or (day.month in months and day.day in days):
            return None
        return "date_mismatch"

    # 상대 날짜 1: 요일이 하나만 적혀 있으면 그 요일이어야 하고, 이번 주·다음 주도 맞아야 한다
    weekdays = {a or b for a, b in _WEEKDAY.findall(evidence)}
    if len(weekdays) == 1:
        if _WEEKDAYS[day.weekday()] not in weekdays:
            return "weekday"
        monday = base - timedelta(days=base.weekday())
        weeks = (day - monday).days // 7  # 0이면 오늘이 든 주(월~일), 1이면 그다음 주
        if _NEXT_WEEK.search(evidence):
            return None if weeks == 1 else "weekday"
        if _THIS_WEEK.search(evidence):
            return None if weeks == 0 else "weekday"
        # "내일 화요일"처럼 날짜와 요일이 붙어 있으면 같은 요일인 다른 주도 제외한다.
        offsets = {offset for pattern, offset in _OFFSET_WORDS for match in pattern.finditer(evidence)
                   if _WEEKDAY.match(evidence[match.end():].lstrip(" ,"))}
        if len(offsets) == 1 and gap not in offsets:
            return "relative"
        return None

    # 상대 날짜 2: 날짜도 요일도 없이 "내일"·"모레"만 있으면 오늘에서 센 날이어야 한다
    if not weekdays and not days:
        offsets = {offset for pattern, offset in _OFFSET_WORDS if pattern.search(evidence)}
        if len(offsets) == 1 and gap != offsets.pop():
            return "relative"
    return None
