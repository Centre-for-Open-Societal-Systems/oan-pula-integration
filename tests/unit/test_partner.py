"""Signing and reading the Partner API's answers."""
import hashlib
import json

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from oan_pula.registry.partner import canonical, parse_response, signed_envelope

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PRIVATE = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
PUBLIC = KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                       serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def verify_like_the_registry(request: dict) -> dict:
    """The checks of farmer-extension odk/signature.py, on the Partner API's {"body": request}."""
    envelope = {"body": request}
    header, message = envelope["body"]["header"], envelope["body"]["message"]
    assert header["sender_id"] == "pula-partner" and header["signature_algorithm"] == "RS256"
    protected = jwt.get_unverified_header(request["signature"])
    assert protected["alg"] == "RS256" and protected["kid"] == "k1"
    claims = jwt.decode(request["signature"], PUBLIC, algorithms=["RS256"], issuer="pula-partner",
                        options={"require": ["iss", "iat", "exp", "message_id", "body_sha256"]})
    expected = hashlib.sha256(json.dumps(message, sort_keys=True, separators=(",", ":"),
                                         allow_nan=False).encode()).hexdigest()
    assert claims["message_id"] == header["message_id"] and claims["body_sha256"] == expected
    assert claims["exp"] - claims["iat"] <= 300
    return claims


def test_signature_passes_the_registry_checks():
    record = {"pula_id": "ET-1", "sections": {"farmer_identity": [{"rid": "ዐ"}]}}
    message = {"search_response": [{"data": {"reg_records": [record]}}]}
    request = signed_envelope(message, message_id="m1", sender_id="pula-partner", kid="k1",
                              private_key_pem=PRIVATE)
    verify_like_the_registry(json.loads(json.dumps(request)))  # survives the trip as JSON


def test_a_changed_message_fails_the_binding():
    request = signed_envelope({"a": 1}, message_id="m1", sender_id="pula-partner", kid="k1",
                              private_key_pem=PRIVATE)
    request["message"]["a"] = 2
    with pytest.raises(AssertionError):
        verify_like_the_registry(request)


def test_canonical_form_ignores_key_order():
    assert canonical({"b": 1, "a": [1, {"d": 2, "c": 3}]}) == canonical({"a": [1, {"c": 3, "d": 2}], "b": 1})


@pytest.mark.parametrize(("body", "correlation", "code", "retryable"), [
    ({"message": {"ack_status": "ACK", "error": {"code": "", "message": ""}, "correlation_id": "c-1"}},
     "c-1", None, False),
    ({"message": {"error": {"code": "REQ-VAL-000", "message": "already received with different data"},
                  "correlation_id": ""}}, None, "REQ-VAL-000", False),
    ({"message": {"error": {"code": "SYS-ERR-001", "message": "x"}, "correlation_id": ""}},
     None, "SYS-ERR-001", True),
    ({"errors": [{"code": "REQ-VAL-001", "message": "bad"}]}, None, "REQ-VAL-001", False),
    ({"response_header": {"response_status": "SUCCESS"},
      "response_body": {"response_payload": {"correlation_id": "c-2"}}}, "c-2", None, False),
    ({"response_header": {"response_status": "ERROR", "response_error_code": "REGP-ERR-001",
                          "response_error_message": "partner"}}, None, "REGP-ERR-001", True),
    ([], None, "BAD_RESPONSE", True),
])
def test_responses(body, correlation, code, retryable):
    result = parse_response(body)
    assert (result.correlation_id, result.error_code, result.retryable) == (correlation, code, retryable)


def test_a_key_kept_on_one_line_in_env_still_signs():
    from pydantic import SecretStr

    from oan_pula.config import Settings
    from oan_pula.worker import signing_key
    settings = Settings.model_construct(signing_private_key_pem=SecretStr(PRIVATE.replace("\n", "\\n")))
    request = signed_envelope({}, message_id="m", sender_id="pula-partner", kid="k1",
                              private_key_pem=signing_key(settings))
    verify_like_the_registry(request)
