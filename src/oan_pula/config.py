"""Settings, read from the environment (prefix OAN_PULA_).

The `*_policy` settings hold defaults for decisions that are still open in
docs/implementation-plan.md §8. Each names its question.
"""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OAN_PULA_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://oan_pula:oan_pula@localhost:5432/oan_pula"
    api_key: SecretStr = SecretStr("")
    admin_api_key: SecretStr = SecretStr("")
    max_request_bytes: int = 64 * 1024 * 1024

    # The registry's database, and the object store it keeps files in.
    registry_database_url: str = "postgresql+psycopg://registry@localhost:5432/farmer_registry_db"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "admin"
    minio_secret_key: SecretStr = SecretStr("")
    minio_secure: bool = False
    # The id service behind FR- and HH- ids.
    id_service_url: str = "http://functional-id-generation-service-url/v1"
    farmer_register_id: str = "a1a4d25a-1cd4-4356-abac-985a0b3c6bcd"
    farmer_intake_form_id: str = "a1a4d25a-1cd4-4356-abac-8782382649"
    registry_actor: str = "pula-integration"

    # How new farmers reach the registry. "pipeline": signed to the Partner API, through
    # the Pula enricher and approval. "direct": written to the register tables. Updates
    # and land information are written directly in both, until they move to change requests.
    delivery: Literal["direct", "pipeline"] = "direct"
    partner_api_url: str = "http://farmer-registry-partner-api:8000"
    data_model: str = "PULA_TO_FARMER_INTAKE"
    sender_id: str = "pula-partner"
    signing_kid: str = ""
    signing_private_key_pem: SecretStr = SecretStr("")
    track_interval_seconds: int = 15

    # The Pula approver: a service account that decides AWE tasks. Off unless asked for.
    approver_enabled: bool = False
    awe_url: str = "http://awe:8000"
    approver_token_url: str = ""
    approver_client_id: str = "pula-approver"
    approver_client_secret: SecretStr = SecretStr("")

    # Media
    max_image_bytes: int = 5 * 1024 * 1024
    max_pdf_bytes: int = 10 * 1024 * 1024
    media_fetch_timeout_seconds: float = 30.0
    # The worker runs next to the registry, so it fetches only from Pula's storage.
    media_allowed_host_suffixes: list[str] = [".amazonaws.com"]
    # https only. A local test may add "http", with the registry's MinIO standing in for S3
    # (docs/local-e2e-testing.md); never in a deployment.
    media_allowed_schemes: list[str] = ["https"]

    # Worker
    celery_broker_url: str = "redis://localhost:6379/0"
    dispatch_interval_seconds: int = 30
    dispatch_batch_size: int = 200
    lease_seconds: int = 300
    max_attempts: int = 8
    backoff_base_seconds: int = 30
    backoff_max_seconds: int = 3600
    head_wait_timeout_days: int = 7

    # As MAVUNO_IMPORT_ALLOW_UPDATES: when off, a matched farmer is skipped.
    allow_updates: bool = True

    # Farm GPS: [longitude, latitude] inside Ethiopia. Required on every farmer sent; an
    # additional farmer without its own takes the head's (one household, one farm).
    require_coordinates: bool = True

    # Open decisions
    no_land_policy: Literal["omit", "reject"] = "omit"  # Q6
    non_geez_name_policy: Literal["reject", "drop"] = "reject"  # Q11


@lru_cache
def get_settings() -> Settings:
    return Settings()
