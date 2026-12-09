"""Amazon Bedrock 호출 (Converse API).

API 키가 없다. Lambda 실행 역할의 bedrock:InvokeModel 권한으로 부른다.
출력 형식은 "도구 하나를 반드시 쓰게" 해서 맞춘다: 도구의 입력 스키마가 곧 우리가 받을 JSON이다.
"""
import json

TIMEOUT_SECONDS = 15  # Lambda 제한(20초)보다 짧게 잡아 504로 답할 시간을 남긴다
MAX_TOKENS = 1500
TOOL_NAME = "save_events"

_client = None


class ModelError(Exception):
    """모델 호출 실패. kind: timeout, model_error, model_format"""

    def __init__(self, kind, detail=""):
        super().__init__(detail or kind)
        self.kind = kind
        self.detail = detail


def _get_client():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        _client = boto3.client("bedrock-runtime", config=Config(
            connect_timeout=3, read_timeout=TIMEOUT_SECONDS, retries={"total_max_attempts": 1}))
    return _client


def is_claude(model_id):
    return ".anthropic." in model_id or model_id.startswith("anthropic.")


def build_request(system, user, model_id, schema):
    """Converse 요청 본문. 모델마다 받는 설정이 달라 여기서 맞춘다.

    Nova: temperature 0으로 출력을 고정한다.
    Claude: 최신 모델은 temperature를 바꾸면 400을 낸다. 그래서 보내지 않는다.
            또 생각(thinking)이 켜져 있으면 "이 도구를 꼭 써라"(toolChoice tool)를 거절하므로 생각을 끈다.
    """
    claude = is_claude(model_id)
    request = {
        "modelId": model_id,
        "system": [{"text": system}],
        "messages": [{"role": "user", "content": [{"text": user}]}],
        "inferenceConfig": {"maxTokens": MAX_TOKENS} if claude else {"maxTokens": MAX_TOKENS, "temperature": 0},
        "toolConfig": {
            "tools": [{"toolSpec": {
                "name": TOOL_NAME,
                "description": "공지에서 뽑은 일정을 기록한다. 일정이 없으면 events를 빈 배열로 준다.",
                "inputSchema": {"json": schema},
            }}],
            "toolChoice": {"tool": {"name": TOOL_NAME}},
        },
    }
    if claude:
        request["additionalModelRequestFields"] = {"thinking": {"type": "disabled"}}
    return request


def call_model(system, user, model_id, schema):
    """프롬프트를 보내고 (JSON으로 읽은 결과, 토큰 사용량)을 돌려준다."""
    from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError

    try:
        response = _get_client().converse(**build_request(system, user, model_id, schema))
    except (ReadTimeoutError, ConnectTimeoutError) as exc:
        raise ModelError("timeout", type(exc).__name__) from exc
    except ClientError as exc:  # 권한 없음, 호출 한도 초과, 없는 모델 ID 등
        code = exc.response.get("Error", {}).get("Code", "unknown")
        raise ModelError("timeout" if code == "ModelTimeoutException" else "model_error", code) from exc
    except BotoCoreError as exc:  # 연결 실패, 자격 증명 없음 등
        raise ModelError("model_error", type(exc).__name__) from exc

    return read_response(response)


def read_response(response):
    """Converse 응답에서 (일정 JSON, 토큰 사용량)을 꺼낸다."""
    used = response.get("usage") or {}
    usage = {"input_tokens": used.get("inputTokens"), "output_tokens": used.get("outputTokens")}

    stop = response.get("stopReason")
    if stop == "max_tokens":  # 출력이 중간에 잘림
        raise ModelError("model_format", "stop_max_tokens")
    if stop not in ("tool_use", "end_turn"):  # content_filtered 등
        raise ModelError("model_error", f"stop_{stop}")

    blocks = ((response.get("output") or {}).get("message") or {}).get("content") or []
    for block in blocks:
        data = (block.get("toolUse") or {}).get("input")
        if isinstance(data, dict):
            return data, usage

    # 도구를 쓰지 않고 글로 답한 경우: 글 안의 JSON을 읽어 본다
    text = "".join(block.get("text", "") for block in blocks)
    try:
        return json.loads(text[text.find("{"):text.rfind("}") + 1]), usage
    except ValueError as exc:
        raise ModelError("model_format", "not_json") from exc
