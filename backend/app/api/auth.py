"""Login por código temporário enviado por e-mail (sem senha).

Fluxo: POST /auth/codigo envia um código de 6 dígitos; POST /auth/sessoes
troca e-mail + código por um token de sessão (Bearer) usado nas demais rotas.
"""

import logging
import re
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_sessao, require_usuario
from app.core.config import settings
from app.db.session import get_session
from app.models import CodigoAcesso, Sessao, Usuario
from app.schemas import (
    CriarSessaoRequest,
    SessaoResponse,
    SolicitarCodigoRequest,
    UsuarioResponse,
)
from app.services.auth import (
    gerar_codigo,
    gerar_token,
    hash_segredo,
    normalizar_email,
    utcnow,
)
from app.services.email import enviar_codigo_acesso

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _codigo_invalido() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Código inválido ou expirado",
    )


@router.post("/codigo", status_code=status.HTTP_202_ACCEPTED)
async def solicitar_codigo(
    payload: SolicitarCodigoRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict:
    email = normalizar_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="E-mail inválido")

    agora = utcnow()
    # Um novo pedido invalida códigos anteriores ainda não consumidos.
    await session.execute(
        update(CodigoAcesso)
        .where(CodigoAcesso.email == email, CodigoAcesso.consumido_em.is_(None))
        .values(consumido_em=agora)
    )
    codigo = gerar_codigo()
    session.add(
        CodigoAcesso(
            email=email,
            codigo_hash=hash_segredo(codigo),
            expira_em=agora + timedelta(minutes=settings.auth_codigo_ttl_minutos),
        )
    )
    await session.commit()

    try:
        await enviar_codigo_acesso(email, codigo, settings.auth_codigo_ttl_minutos)
    except Exception:
        logger.exception("Falha ao enviar código de acesso para %s", email)

    return {"detail": "Se o e-mail estiver correto, o código foi enviado."}


@router.post(
    "/sessoes",
    status_code=status.HTTP_201_CREATED,
    response_model=SessaoResponse,
)
async def criar_sessao(
    payload: CriarSessaoRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SessaoResponse:
    email = normalizar_email(payload.email)
    agora = utcnow()

    result = await session.execute(
        select(CodigoAcesso)
        .where(CodigoAcesso.email == email, CodigoAcesso.consumido_em.is_(None))
        .order_by(CodigoAcesso.id.desc())
        .limit(1)
    )
    codigo_db = result.scalar_one_or_none()
    if (
        codigo_db is None
        or codigo_db.expira_em <= agora
        or codigo_db.tentativas >= settings.auth_max_tentativas_codigo
    ):
        raise _codigo_invalido()

    if codigo_db.codigo_hash != hash_segredo(payload.codigo):
        codigo_db.tentativas += 1
        await session.commit()
        raise _codigo_invalido()

    codigo_db.consumido_em = agora

    result = await session.execute(select(Usuario).where(Usuario.email == email))
    usuario = result.scalar_one_or_none()
    if usuario is None:
        usuario = Usuario(email=email)
        session.add(usuario)
        await session.flush()
    usuario.ultimo_login_em = agora

    token = gerar_token()
    expira_em = agora + timedelta(hours=settings.auth_sessao_ttl_horas)
    session.add(
        Sessao(
            token_hash=hash_segredo(token),
            usuario_id=usuario.id,
            expira_em=expira_em,
        )
    )
    await session.commit()

    return SessaoResponse(token=token, expira_em=expira_em, email=usuario.email)


@router.get("/me", response_model=UsuarioResponse)
async def me(usuario: Annotated[Usuario, Depends(require_usuario)]) -> UsuarioResponse:
    return UsuarioResponse(id=usuario.id, email=usuario.email)


@router.delete("/sessoes/atual", status_code=status.HTTP_204_NO_CONTENT)
async def encerrar_sessao(
    sessao: Annotated[Sessao, Depends(require_sessao)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    # `sessao` veio de outra sessão (a da dependência); merge a anexa aqui.
    sessao_db = await session.merge(sessao)
    sessao_db.encerrada_em = utcnow()
    await session.commit()
