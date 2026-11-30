"""Fixtures globais da suíte.

O app protege os endpoints com `require_usuario` (Bearer token). A maior
parte dos testes exercita regras de negócio, não autenticação, então este
conftest substitui a dependência por um usuário falso. Testes que precisam
do fluxo real de auth usam a marca `@pytest.mark.real_auth`."""

from collections.abc import Iterator

import pytest

from app.api.deps import require_usuario
from app.main import app
from app.models import Usuario


@pytest.fixture(autouse=True)
def _usuario_autenticado(request: pytest.FixtureRequest) -> Iterator[None]:
    if request.node.get_closest_marker("real_auth"):
        yield
        return
    usuario = Usuario(id=1, email="teste@example.com")
    app.dependency_overrides[require_usuario] = lambda: usuario
    yield
    app.dependency_overrides.pop(require_usuario, None)
