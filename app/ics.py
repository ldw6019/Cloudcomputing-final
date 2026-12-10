"""추출한 일정을 캘린더 파일(.ics, RFC 5545)로 만들고 S3에 둔다.

요청 1건 = 파일 1개. 일정이 여러 개면 파일 하나에 VEVENT를 여러 개 넣는다.
캘린더 앱에서 이 파일을 가져오면 들어 있는 일정이 한 번에 등록된다.
버킷은 비공개다. 내려받기는 Lambda가 만든 1시간짜리 미리 서명된 URL로만 한다.
"""
from datetime import date, datetime, timedelta, timezone

LINK_SECONDS = 3600
TZID = "Asia/Seoul"
# 한국은 서머타임이 없어 표준시 하나만 적으면 된다
VTIMEZONE = ["BEGIN:VTIMEZONE", f"TZID:{TZID}", "BEGIN:STANDARD", "DTSTART:19700101T000000",
             "TZOFFSETFROM:+0900", "TZOFFSETTO:+0900", "TZNAME:KST", "END:STANDARD", "END:VTIMEZONE"]


def key_for(request_id):
    return f"ics/{request_id}.ics"


def build(events, request_id, now=None):
    """일정 목록 -> .ics 글. 시각이 없으면 종일 일정, 끝 시각이 없으면 1시간짜리로 둔다."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//coldstart//notice-extract//KO", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", *VTIMEZONE]
    for i, event in enumerate(events):
        day = date.fromisoformat(event["date"])
        lines += ["BEGIN:VEVENT", f"UID:{request_id}-{i}@coldstart", f"DTSTAMP:{stamp}",
                  "SUMMARY:" + escape(event["title"])]
        if event.get("start"):
            lines.append(f"DTSTART;TZID={TZID}:{day:%Y%m%d}T{event['start'].replace(':', '')}00")
            if event.get("end"):
                lines.append(f"DTEND;TZID={TZID}:{day:%Y%m%d}T{event['end'].replace(':', '')}00")
            else:
                lines.append("DURATION:PT1H")
        else:
            lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        if event.get("place"):
            lines.append("LOCATION:" + escape(event["place"]))
        note = "공지 근거: " + event.get("evidence", "")
        if event.get("start") and not event.get("end"):
            note += "\n(끝 시각이 공지에 없어 1시간으로 넣었습니다)"
        lines += ["DESCRIPTION:" + escape(note), "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line, limit=75):
    """한 줄은 75바이트까지. 넘으면 줄을 바꾸고 공백 하나로 잇는다. 한글이 바이트 중간에서 잘리지 않게 글자 단위로 자른다."""
    out, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > limit:
            out.append(current)
            current, size = " ", 1
        current += char
        size += width
    out.append(current)
    return "\r\n".join(out)


class S3Files:
    def __init__(self, bucket):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        # 미리 서명된 URL은 서명 버전 4, 리전 주소로 만든다
        self.client = boto3.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))

    def put(self, key, body):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body.encode("utf-8"),
                               ContentType="text/calendar; charset=utf-8")

    def link(self, key):
        return self.client.generate_presigned_url("get_object", ExpiresIn=LINK_SECONDS, Params={
            "Bucket": self.bucket, "Key": key,
            "ResponseContentType": "text/calendar; charset=utf-8",
            "ResponseContentDisposition": 'attachment; filename="schedule.ics"',
        })


class MemoryFiles:
    """시험과 로컬 실행용."""

    def __init__(self):
        self.files = {}

    def put(self, key, body):
        self.files[key] = body

    def link(self, key):
        return f"memory://{key}"
