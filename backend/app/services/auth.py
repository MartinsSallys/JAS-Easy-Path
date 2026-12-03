"""Helpers do login por código de e-mail: geração e hash de segredos.

Tanto o código de 6 dígitos quanto o token de sessão são persistidos apenas
como hash SHA-256 — o banco nunca guarda o valor que o usuário recebe."""

import hashlib
import secrets
from datetime import UTC, datetime


def utcnow() -> datetime:
    """Instante atual em UTC naive — mesmo formato gravado por func.now()."""
    return datetime.now(UTC).replace(tzinfo=None)


def gerar_codigo() -> str:
    """Código de acesso de 6 dígitos."""
    return f"{secrets.randbelow(1_000_000):06d}"


def gerar_token() -> str:
    """Token de sessão opaco (256 bits de entropia)."""
    return secrets.token_urlsafe(32)


def hash_segredo(valor: str) -> str:
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def normalizar_email(email: str) -> str:
    return email.strip().lower()
