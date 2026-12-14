"""
P.R.I.S.M. — Runtime configuration
==================================
Every operational knob lives here, read once from the environment (prefix
``PRISM_``) with a documented default. Nothing else in the codebase reads
``os.environ`` for behaviour, so the deploy surface is exactly this file.

Values are chosen for a single 4-vCPU / 8 GB box (LAUNCH_PLAN §4). The memory
model is deliberately arithmetic, not hope: every queued check can hold at most
``max_request_bytes`` of raw upload, and at most ``max_pending_jobs`` checks can
be queued, so worst-case upload memory is bounded by their product.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List, Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.9.0"
MiB = 1024 * 1024


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRISM_", env_file=".env", extra="ignore")

    # ── Deployment ──────────────────────────────────────────────────────────
    env: Literal["dev", "test", "prod"] = "dev"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173"
    trust_proxy: bool = Field(
        default=False,
        description="Honour X-Forwarded-For for rate limiting. Only enable behind a reverse proxy you control.",
    )
    log_format: Literal["text", "json"] = "text"
    log_level: str = "INFO"
    sentry_dsn: str = ""
    docs_enabled: Optional[bool] = Field(
        default=None,
        description="Serve /docs + /openapi.json. Unset = on everywhere except prod. The public demo turns it on.",
    )

    # ── Upload guards ───────────────────────────────────────────────────────
    max_file_bytes: int = 20 * MiB
    max_request_bytes: int = Field(
        default=60 * MiB,
        description="Aggregate cap on paper + all references in one check (413 above).",
    )
    max_reference_files: int = 25
    max_pdf_pages: int = 300
    max_document_chars: int = 2_000_000

    # ── Worker / queue ──────────────────────────────────────────────────────
    worker_threads: int = Field(default=2, description="Concurrent checks. Torch already multi-threads inside each.")
    max_pending_jobs: int = Field(default=16, description="Queued (not yet running) checks before 503.")
    job_ttl_seconds: int = Field(default=1800, description="Results are purged from the job store after this.")
    max_wait_seconds: float = Field(
        default=240.0, ge=0,
        description="How long `POST /check?wait=true` holds the request open before falling back to 202 + "
                    "polling (ADR-0034). Keep it under the host's request timeout — Vercel Hobby cuts at 300 s. "
                    "0 = ignore `wait`.",
    )
    max_jobs: int = 200
    database_url: Optional[str] = Field(
        default=None,
        description="Postgres DSN for the job store (ADR-0029). Unset = in-process memory, one replica only.",
    )
    database_pool_size: int = Field(default=4, ge=1, description="Max pooled connections to Postgres.")
    result_cache_size: int = 64
    result_cache_ttl_seconds: int = 1800

    # ── Authentication + per-user quota (ADR-0030) ──────────────────────────
    auth_required: bool = Field(default=False, description="Require a signed-in user to submit/poll. False = anonymous allowed.")
    auth_jwt_secret: str = Field(default="", description="Supabase project JWT secret (HS256 tokens).")
    auth_jwks_url: str = Field(default="", description="JWKS URL for asymmetric tokens, e.g. https://<ref>.supabase.co/auth/v1/.well-known/jwks.json")
    auth_issuer: str = Field(default="", description="Expected `iss` (e.g. https://<ref>.supabase.co/auth/v1). Empty = not checked.")
    auth_audience: str = Field(default="authenticated", description="Expected `aud`. Empty = not checked.")
    auth_leeway_seconds: int = Field(default=30, ge=0)
    quota_checks: int = Field(default=0, ge=0, description="Checks a signed-in user may submit per window. 0 = unlimited.")
    quota_window_seconds: int = Field(default=86400, ge=60)

    # ── Coaching (W9, ADR-0031): a model phrases the fix; rules decide what it is ────────
    coach_enabled: bool = Field(default=False, description="Phrase per-flag coaching with a language model. Needs an API key.")
    coach_provider: Literal["openai"] = "openai"
    openai_api_key: str = Field(default="", description="Only the flagged passage + source excerpt are ever sent.")
    coach_model: str = "gpt-4o-mini"
    coach_max_per_check: int = Field(default=3, ge=0, le=10, description="Model calls per check (highest-priority flags first).")
    coach_max_calls_per_day: int = Field(default=500, ge=0, description="Process-wide daily cap; 0 = unlimited.")
    coach_timeout_seconds: float = Field(default=20.0, gt=0)
    coach_cache_entries: int = Field(default=2000, ge=0)

    # ── Rate limiting (per client IP; in-process; anonymous users only once auth is on) ──
    rate_limit_submissions: int = Field(default=12, description="Submissions allowed per window per IP. 0 disables.")
    rate_limit_window_seconds: int = 600

    # ── Matching ────────────────────────────────────────────────────────────
    paraphrase_threshold: float = 0.66      # reporting floor (ADR-0013 / ADR-0017)
    confident_threshold: float = 0.78       # confidence cutoff (ADR-0017)
    numeric_guard: bool = Field(
        default=True,
        description="Move a confident paraphrase match to `review` when it and its source state numbers "
                    "but share none (ADR-0026). Never hides a match; false = off.",
    )
    numeric_guard_gate: float = Field(
        default=0.20, ge=0.0, le=1.0,
        description="Numeric agreement at or below which the guard fires. 0.20 is where the "
                    "catch/cost ratio peaks on MRPC, STS-B and QQP independently (ADR-0026).",
    )
    confidence_scaling: bool = Field(
        default=True,
        description="Raise the confidence cutoff as the source corpus grows (ADR-0024). The matcher takes a max "
                    "over every source sentence, so a fixed cutoff over-asserts at scale. Off = fixed cutoff.",
    )
    confidence_scale_k: float = Field(default=0.06, description="Cutoff increase per decade of corpus size.")
    confidence_scale_pivot: int = Field(default=500, description="Corpus size at which the base cutoff applies.")
    confidence_ceiling: float = Field(default=0.92, description="The scaled cutoff never exceeds this.")
    max_source_sentences: int = 6000
    embedding_cache_entries: int = Field(
        default=50_000,
        description="Cached sentence embeddings (ADR-0023). ~1.5 KB each at 384 dims, so 50k ≈ 75 MB. "
                    "Set 0 to disable. A re-check after edits is ~6x faster with this warm.",
    )
    rerank: bool = Field(default=False, description="Cross-encoder rerank of borderline matches (W4, opt-in).")
    rerank_model: str = "cross-encoder-stsb"
    warmup_models: bool = Field(default=False, description="Load the embedder at startup so /health/ready is honest.")

    # ── PRISM Kiosk IoT integration ──────────────────────────────────────────
    kiosk_enabled: bool = Field(default=False, description="Enable the local PRISM Kiosk REST/MQTT integration.")
    kiosk_sqlite_path: str = "data/prism_kiosk.sqlite3"
    kiosk_reference_dir: str = "reference_library"
    kiosk_camera_index: int = Field(default=0, ge=0)
    kiosk_retention_days: int = Field(default=30, ge=1, le=3650)
    kiosk_mqtt_host: str = "127.0.0.1"
    kiosk_mqtt_port: int = Field(default=1883, ge=1, le=65535)
    kiosk_mqtt_username: str = ""
    kiosk_mqtt_password: str = ""
    kiosk_mqtt_client_id: str = "prism-kiosk-backend"
    kiosk_mqtt_tls: bool = False
    kiosk_enrollment_token: str = Field(default="", description="Optional secret required to enroll RFID cards; keep in environment only.")

    # ── Academic corpus ─────────────────────────────────────────────────────
    academic_enabled: bool = True
    academic_timeout_seconds: float = 10.0
    contact_email: str = Field(
        default="",
        description="Sent in the User-Agent to OpenAlex (polite pool) and arXiv. Set it in production.",
    )
    s2_api_key: str = Field(
        default="",
        description="Semantic Scholar API key. The provider is enabled only when set (unauthenticated calls get 429).",
    )
    academic_fulltext: bool = Field(
        default=True,
        description="Download open-access PDFs for the most relevant candidates and match against full text (W4b).",
    )
    academic_fulltext_max_docs: int = Field(default=8, description="Max OA PDFs fetched per check.")
    academic_fulltext_max_bytes: int = 15 * MiB
    academic_fulltext_timeout_seconds: float = 15.0

    @property
    def academic_providers(self) -> tuple:
        base = ("openalex", "arxiv")
        return base + (("semanticscholar",) if self.s2_api_key else ())

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @property
    def origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"

    @property
    def docs_url(self) -> Optional[str]:
        on = self.docs_enabled if self.docs_enabled is not None else not self.is_prod
        return "/docs" if on else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
