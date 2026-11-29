"""Valida parsing de variáveis de ambiente usadas no deploy (Render/Neon)."""

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings, settings
from app.db import session as session_module


def test_database_url_default_uses_asyncpg() -> None:
    assert Settings(_env_file=None).database_url.startswith("postgresql+asyncpg://")


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://"])
def test_database_url_converte_schemes_comuns(
    monkeypatch: pytest.MonkeyPatch, scheme: str
) -> None:
    """Provedores como Neon entregam postgres:// — vira asyncpg."""
    monkeypatch.setenv("DATABASE_URL", f"{scheme}u:p@host/db?ssl=require")
    assert (
        Settings(_env_file=None).database_url
        == "postgresql+asyncpg://u:p@host/db?ssl=require"
    )


def test_database_url_preserva_driver_explicito(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./dev.db")
    assert Settings(_env_file=None).database_url == "sqlite+aiosqlite:///./dev.db"


def test_database_url_traduz_params_libpq(monkeypatch: pytest.MonkeyPatch) -> None:
    """O Neon usa sslmode/channel_binding; o asyncpg quer ssl=."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://u:p@host/db?channel_binding=require&sslmode=require",
    )
    assert (
        Settings(_env_file=None).database_url
        == "postgresql+asyncpg://u:p@host/db?ssl=require"
    )


def test_cors_origins_aceita_url_unica(monkeypatch: pytest.MonkeyPatch) -> None:
    """Caso comum no dashboard do Render: colar a URL do frontend."""
    monkeypatch.setenv("CORS_ORIGINS", "https://jas-easy-path.pages.dev")
    assert Settings(_env_file=None).cors_origins == ["https://jas-easy-path.pages.dev"]


def test_cors_origins_aceita_lista_com_virgula(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://jas-easy-path.pages.dev, https://preview.pages.dev",
    )
    assert Settings(_env_file=None).cors_origins == [
        "https://jas-easy-path.pages.dev",
        "https://preview.pages.dev",
    ]


def test_cors_origins_aceita_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.pages.dev","https://b.dev"]')
    assert Settings(_env_file=None).cors_origins == ["https://a.pages.dev", "https://b.dev"]


def test_auto_create_tables_padrao_e_desligavel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings(_env_file=None).auto_create_tables is True
    monkeypatch.setenv("AUTO_CREATE_TABLES", "false")
    assert Settings(_env_file=None).auto_create_tables is False


async def _table_names(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    async with engine.connect() as conn:
        names = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
    await engine.dispose()
    return names


def test_init_db_cria_tabelas_quando_ligado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_url = f"sqlite+aiosqlite:///{(tmp_path / 'on.db').as_posix()}"
    test_engine = create_async_engine(database_url)
    monkeypatch.setattr(session_module, "engine", test_engine)
    monkeypatch.setattr(settings, "auto_create_tables", True)

    asyncio.run(session_module.init_db())
    asyncio.run(test_engine.dispose())

    names = asyncio.run(_table_names(database_url))
    assert {"depositos", "entregas", "rotas"} <= set(names)


def test_init_db_nao_cria_tabelas_quando_desligado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Em produção o esquema é do Alembic: o boot não pode criar tabelas
    sem registrar alembic_version (quebraria `alembic upgrade head`)."""
    database_url = f"sqlite+aiosqlite:///{(tmp_path / 'off.db').as_posix()}"
    test_engine = create_async_engine(database_url)
    monkeypatch.setattr(session_module, "engine", test_engine)
    monkeypatch.setattr(settings, "auto_create_tables", False)

    asyncio.run(session_module.init_db())
    asyncio.run(test_engine.dispose())

    assert asyncio.run(_table_names(database_url)) == []
