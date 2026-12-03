import json
from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # App
    app_name: str = "JAS Easy Path API"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/rotacerta"
    database_echo: bool = False
    # Em produção (Render/Neon) usar AUTO_CREATE_TABLES=false e gerir o
    # esquema com `alembic upgrade head` no comando de inicialização.
    auto_create_tables: bool = True

    # Geocoding - Nominatim
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = "jas-easy-path/1.0"
    nominatim_rate_limit: float = 1.0  # requests per second

    # Matrix - OpenRouteService
    ors_base_url: str = "https://api.openrouteservice.org"
    ors_api_key: str = ""  # Set in .env
    ors_rate_limit: int = 40  # requests per minute
    ors_max_locations: int = 50

    # Optimization
    ortools_time_limit_seconds: int = 30
    ortools_first_solution_strategy: str = "PATH_CHEAPEST_ARC"

    # Auth — login por código temporário enviado por e-mail.
    auth_codigo_ttl_minutos: int = 10
    auth_sessao_ttl_horas: int = 24
    auth_max_tentativas_codigo: int = 5

    # Resend — envio do código. Sem RESEND_API_KEY a API roda em modo dev:
    # o código é registrado no log em vez de enviado por e-mail.
    resend_api_key: str = ""
    resend_base_url: str = "https://api.resend.com"
    email_from: str = "JAS Easy Path <onboarding@resend.dev>"

    # CORS — aceita URL única, lista separada por vírgula ou array JSON.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://localhost:3000",
    ]

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        """Converte URLs comuns de provedores (postgres://, postgresql://)
        para o driver asyncpg usado pela aplicação. Traduz parâmetros no
        estilo libpq que o asyncpg não aceita: sslmode -> ssl e remove
        channel_binding (o Neon inclui ambos na connection string)."""
        if not isinstance(value, str):
            return value
        for scheme in ("postgres://", "postgresql://"):
            if value.startswith(scheme):
                value = "postgresql+asyncpg://" + value[len(scheme):]
                break
        if "+asyncpg://" not in value:
            return value
        parsed = urlsplit(value)
        query = [
            ("ssl" if key == "sslmode" else key, val)
            for key, val in parse_qsl(parsed.query, keep_blank_values=True)
            if key != "channel_binding"
        ]
        return urlunsplit(parsed._replace(query=urlencode(query)))

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                return json.loads(raw)
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value


settings = Settings()
