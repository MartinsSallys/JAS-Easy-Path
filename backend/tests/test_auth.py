"""Fluxo real de login por código de e-mail e proteção dos endpoints."""

from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.api import auth as auth_api
from app.db.session import Base, get_session
from app.main import app
from app.models import CodigoAcesso, Sessao, Usuario
from app.services.auth import hash_segredo, utcnow

API = "/api/v1"
HTTP_OK = 200
HTTP_CREATED = 201
HTTP_ACCEPTED = 202
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401
HTTP_UNPROCESSABLE = 422

EMAIL = "lojista@example.com"

pytestmark = [pytest.mark.asyncio, pytest.mark.real_auth]


@pytest.fixture
async def session_maker() -> AsyncIterator[async_sessionmaker]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield maker
    await engine.dispose()


@pytest.fixture
async def codigo_enviado(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Intercepta o envio de e-mail e guarda os códigos "enviados"."""
    enviados: list[str] = []

    async def fake_envio(destinatario: str, codigo: str, ttl: int) -> bool:
        enviados.append(codigo)
        return True

    monkeypatch.setattr(auth_api, "enviar_codigo_acesso", fake_envio)
    return enviados


@pytest.fixture
async def client(
    session_maker: async_sessionmaker,
) -> AsyncIterator[AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.pop(get_session, None)


async def _login(client: AsyncClient, codigo_enviado: list[str]) -> str:
    """Pede código, confirma e devolve o token da sessão criada."""
    pedir = await client.post(f"{API}/auth/codigo", json={"email": EMAIL})
    assert pedir.status_code == HTTP_ACCEPTED
    verificar = await client.post(
        f"{API}/auth/sessoes",
        json={"email": EMAIL, "codigo": codigo_enviado[-1]},
    )
    assert verificar.status_code == HTTP_CREATED
    return verificar.json()["token"]


async def test_endpoints_protegidos_sem_token(client: AsyncClient) -> None:
    for path in ("/entregas", "/rotas", "/veiculos", "/depositos"):
        response = await client.get(f"{API}{path}")
        assert response.status_code == HTTP_UNAUTHORIZED, path


async def test_health_permanece_aberto(client: AsyncClient) -> None:
    response = await client.get(f"{API}/health")
    assert response.status_code == HTTP_OK


async def test_fluxo_completo_login_e_sessao(
    client: AsyncClient, codigo_enviado: list[str]
) -> None:
    token = await _login(client, codigo_enviado)
    headers = {"Authorization": f"Bearer {token}"}

    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == HTTP_OK
    assert me.json()["email"] == EMAIL

    # Com sessão válida, os endpoints protegidos respondem normalmente.
    entregas = await client.get(f"{API}/entregas", headers=headers)
    assert entregas.status_code == HTTP_OK


async def test_codigo_incorreto_incrementa_tentativas(
    client: AsyncClient, codigo_enviado: list[str], session_maker
) -> None:
    await client.post(f"{API}/auth/codigo", json={"email": EMAIL})
    errado = "000000" if codigo_enviado[-1] != "000000" else "111111"

    response = await client.post(
        f"{API}/auth/sessoes", json={"email": EMAIL, "codigo": errado}
    )
    assert response.status_code == HTTP_UNAUTHORIZED

    async with session_maker() as session:
        registro = (
            await session.execute(
                select(CodigoAcesso).where(CodigoAcesso.email == EMAIL)
            )
        ).scalar_one()
    assert registro.tentativas == 1


async def test_codigo_so_funciona_uma_vez(
    client: AsyncClient, codigo_enviado: list[str]
) -> None:
    token = await _login(client, codigo_enviado)
    assert token

    reuso = await client.post(
        f"{API}/auth/sessoes",
        json={"email": EMAIL, "codigo": codigo_enviado[-1]},
    )
    assert reuso.status_code == HTTP_UNAUTHORIZED


async def test_novo_pedido_invalida_codigo_anterior(
    client: AsyncClient, codigo_enviado: list[str]
) -> None:
    await client.post(f"{API}/auth/codigo", json={"email": EMAIL})
    primeiro = codigo_enviado[-1]
    await client.post(f"{API}/auth/codigo", json={"email": EMAIL})
    assert codigo_enviado[-1] != primeiro

    antigo = await client.post(
        f"{API}/auth/sessoes", json={"email": EMAIL, "codigo": primeiro}
    )
    assert antigo.status_code == HTTP_UNAUTHORIZED


async def test_codigo_expirado_nao_autentica(
    client: AsyncClient, session_maker
) -> None:
    expirado = "654321"
    async with session_maker() as session:
        session.add(
            CodigoAcesso(
                email=EMAIL,
                codigo_hash=hash_segredo(expirado),
                expira_em=utcnow() - timedelta(minutes=1),
            )
        )
        await session.commit()

    response = await client.post(
        f"{API}/auth/sessoes", json={"email": EMAIL, "codigo": expirado}
    )
    assert response.status_code == HTTP_UNAUTHORIZED


async def test_logout_encerra_sessao(
    client: AsyncClient, codigo_enviado: list[str]
) -> None:
    token = await _login(client, codigo_enviado)
    headers = {"Authorization": f"Bearer {token}"}

    logout = await client.delete(f"{API}/auth/sessoes/atual", headers=headers)
    assert logout.status_code == HTTP_NO_CONTENT

    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == HTTP_UNAUTHORIZED


async def test_sessao_expirada_e_rejeitada(
    client: AsyncClient, session_maker
) -> None:
    async with session_maker() as session:
        usuario = Usuario(email=EMAIL)
        session.add(usuario)
        await session.flush()
        session.add(
            Sessao(
                token_hash=hash_segredo("token-expirado"),
                usuario_id=usuario.id,
                expira_em=utcnow() - timedelta(hours=1),
            )
        )
        await session.commit()

    response = await client.get(
        f"{API}/auth/me", headers={"Authorization": "Bearer token-expirado"}
    )
    assert response.status_code == HTTP_UNAUTHORIZED


async def test_email_invalido_rejeitado(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/codigo", json={"email": "nao-e-email"}
    )
    assert response.status_code == HTTP_UNPROCESSABLE
