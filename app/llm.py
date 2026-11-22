"""Claude API 호출.

API 키는 코드나 환경변수에 두지 않는다. 배포 환경에서는 Secrets Manager에서 읽고
(환경변수 AI_SECRET_NAME에는 비밀값의 이름만 있다), 로컬에서는 SDK가
ANTHROPIC_API_KEY를 읽는다.
"""
import json
import os

TIMEOUT_SECONDS = 15.0  # Lambda 제한(20초)보다 짧게 잡아 504로 답할 시간을 남긴다
MAX_TOKENS = 16000

_client = None


class ModelError(Exception):
    """모델 호출 실패. kind: timeout, model_error, model_format"""

    def __init__(self, kind, detail=""):
        super().__init__(detail or kind)
        self.kind = kind
        self.detail = detail


def _read_api_key():
    name = os.environ.get("AI_SECRET_NAME")
    if not name:
        return None  # 로컬 실행: SDK가 ANTHROPIC_API_KEY를 읽는다
    import boto3

    value = boto3.client("secretsmanager").get_secret_value(SecretId=name)["SecretString"].strip()
    if value.startswith("{"):  # {"ANTHROPIC_API_KEY": "..."} 형태로 넣은 경우
        value = json.loads(value).get("ANTHROPIC_API_KEY", "")
    if not value:
        raise ValueError("비밀값이 비어 있습니다.")
    return value


def _get_client():
    global _client
    if _client is None:
        import anthropic

        api_key = _read_api_key()
        options = {"timeout": TIMEOUT_SECONDS, "max_retries": 0}
        _client = anthropic.Anthropic(api_key=api_key, **options) if api_key else anthropic.Anthropic(**options)
    return _client


def call_model(system, user, model_id, schema):
    """프롬프트를 보내고 (JSON으로 읽은 결과, 토큰 사용량)을 돌려준다."""
    import anthropic

    try:
        client = _get_client()
    except Exception as exc:  # 비밀값을 못 읽었을 때
        raise ModelError("model_error", f"secret:{type(exc).__name__}") from exc

    try:
        response = client.messages.create(
            model=model_id,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": "low",  # 짧은 추출 작업이라 낮게 둔다
                "format": {"type": "json_schema", "schema": schema},
            },
        )
    except anthropic.APITimeoutError as exc:
        raise ModelError("timeout", "api_timeout") from exc
    except anthropic.APIConnectionError as exc:
        raise ModelError("model_error", "connection") from exc
    except anthropic.RateLimitError as exc:
        raise ModelError("model_error", "rate_limit") from exc
    except anthropic.APIStatusError as exc:
        raise ModelError("model_error", f"status_{exc.status_code}") from exc

    usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    if response.stop_reason != "end_turn":  # refusal, max_tokens 등
        kind = "model_format" if response.stop_reason == "max_tokens" else "model_error"
        raise ModelError(kind, f"stop_{response.stop_reason}")

    text = next((block.text for block in response.content if block.type == "text"), None)
    try:
        return json.loads(text), usage
    except (TypeError, ValueError) as exc:
        raise ModelError("model_format", "not_json") from exc
