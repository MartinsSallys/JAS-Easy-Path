"""Dependências de autenticação compartilhadas pelos routers."""

from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_session
from app.models import Sessao, Usuario
from app.services.auth import hash_segredo, utcnow


def _credenciais_invalidas() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sessão inválida ou expirada",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def require_sessao(
    session: Annotated[AsyncSession, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> Sessao:
    """Exige header `Authorization: Bearer <token>` com sessão válida."""
    if authorization is None:
        raise _credenciais_invalidas()
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _credenciais_invalidas()

    result = await session.execute(
        select(Sessao)
        .options(selectinload(Sessao.usuario))
        .where(Sessao.token_hash == hash_segredo(token.strip()))
    )
    sessao = result.scalar_one_or_none()
    if (
        sessao is None
        or sessao.encerrada_em is not None
        or sessao.expira_em <= utcnow()
    ):
        raise _credenciais_invalidas()
    return sessao


async def require_usuario(
    sessao: Annotated[Sessao, Depends(require_sessao)],
) -> Usuario:
    return sessao.usuario
