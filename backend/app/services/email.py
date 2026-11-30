"""Envio de e-mails transacionais via Resend.

Sem RESEND_API_KEY configurada o serviço roda em modo dev: o código é
registrado no log da aplicação em vez de enviado — útil para desenvolvimento
local e testes de integração."""

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_RESEND_TIMEOUT = 10.0


async def enviar_codigo_acesso(destinatario: str, codigo: str, ttl_minutos: int) -> bool:
    """Envia o código de acesso. Retorna True quando o e-mail foi enviado
    de fato; False no modo dev (código apenas no log)."""
    if not settings.resend_api_key:
        logger.info(
            "RESEND_API_KEY ausente — código de acesso para %s: %s",
            destinatario,
            codigo,
        )
        return False

    async with httpx.AsyncClient(timeout=_RESEND_TIMEOUT) as client:
        response = await client.post(
            f"{settings.resend_base_url}/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={
                "from": settings.email_from,
                "to": [destinatario],
                "subject": "Seu código de acesso — JAS Easy Path",
                "text": (
                    f"Seu código de acesso é {codigo}.\n\n"
                    f"Ele expira em {ttl_minutos} minutos e só pode ser usado "
                    "uma vez. Se você não pediu este código, ignore este e-mail."
                ),
            },
        )
        response.raise_for_status()
    return True
