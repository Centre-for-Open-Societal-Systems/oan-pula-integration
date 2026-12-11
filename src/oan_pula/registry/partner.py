"""Send a new farmer to the registry's Partner API, signed the way odk/signature.py verifies it.

The Partner API answers HTTP 200 for errors too, through the data model's DCI response
template. A bad signature comes back as the generic SYS-ERR-001. A repeated message id
with the same message returns the first correlation id, so a retry after a lost answer
is safe; the same id with a different message is refused (REQ-*), and retrying cannot help.
"""
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

MAX_LIFETIME_SECONDS = 300
REQUEST_ERROR_PREFIX = "REQ-"


def canonical(message: Any) -> bytes:
    return json.dumps(message, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def signed_envelope(message: dict[str, Any], *, message_id: str, sender_id: str, kid: str,
                    private_key_pem: str, now: int | None = None) -> dict[str, Any]:
    issued = int(time.time()) if now is None else now
    claims = {"iss": sender_id, "iat": issued, "exp": issued + MAX_LIFETIME_SECONDS, "message_id": message_id,
              "body_sha256": hashlib.sha256(canonical(message)).hexdigest()}
    signature = jwt.encode(claims, private_key_pem, algorithm="RS256", headers={"kid": kid})
    return {"signature": signature,
            "header": {"message_id": message_id, "sender_id": sender_id, "signature_algorithm": "RS256"},
            "message": message}


@dataclass(frozen=True)
class SendResult:
    correlation_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False


def parse_response(body: Any) -> SendResult:
    if not isinstance(body, dict):
        return SendResult(error_code="BAD_RESPONSE", error_message="not a JSON object", retryable=True)
    if isinstance(body.get("errors"), list) and body["errors"]:
        first = body["errors"][0]
        return _failure(str(first.get("code") or ""), first.get("message"))
    header = body.get("response_header")
    if isinstance(header, dict) and header.get("response_status") == "ERROR":
        return _failure(str(header.get("response_error_code") or ""), header.get("response_error_message"))
    message = body.get("message")
    if isinstance(message, dict):
        error = message.get("error") or {}
        if error.get("code"):
            return _failure(str(error["code"]), error.get("message"))
        correlation = message.get("correlation_id")
    else:
        correlation = ((body.get("response_body") or {}).get("response_payload") or {}).get("correlation_id")
    if correlation:
        return SendResult(correlation_id=str(correlation))
    return SendResult(error_code="BAD_RESPONSE", error_message="no correlation id", retryable=True)


def _failure(code: str, message: object) -> SendResult:
    return SendResult(error_code=code or "UNKNOWN", error_message=str(message or ""),
                      retryable=not code.startswith(REQUEST_ERROR_PREFIX))


class PartnerClient:
    def __init__(self, base_url: str, data_model: str, client: httpx.Client) -> None:
        self.url = base_url.rstrip("/") + "/partner/ingest_data"
        self.data_model, self.client = data_model, client

    def send(self, envelope: dict[str, Any]) -> SendResult:
        try:
            response = self.client.post(self.url, params={"data_model": self.data_model}, json=envelope,
                                        timeout=120)
        except httpx.TransportError as error:
            return SendResult(error_code="TRANSPORT", error_message=type(error).__name__, retryable=True)
        if response.status_code != 200:
            return SendResult(error_code=f"HTTP_{response.status_code}", error_message=response.text[:300],
                              retryable=True)
        try:
            return parse_response(response.json())
        except ValueError:
            return SendResult(error_code="BAD_RESPONSE", error_message="not JSON", retryable=True)
