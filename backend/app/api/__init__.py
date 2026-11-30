from fastapi import APIRouter, Depends

from app.api import (
    auth,
    depositos,
    entregas,
    geocoding,
    health,
    matrix,
    rotas,
    veiculos,
)
from app.api.deps import require_usuario

api_router = APIRouter()

# Rotas abertas: health check e o próprio fluxo de login.
api_router.include_router(health.router)
api_router.include_router(auth.router)

# Todas as demais rotas exigem sessão (issue #15).
_protegido = [Depends(require_usuario)]
api_router.include_router(depositos.router, dependencies=_protegido)
api_router.include_router(veiculos.router, dependencies=_protegido)
api_router.include_router(entregas.router, dependencies=_protegido)
api_router.include_router(rotas.router, dependencies=_protegido)
api_router.include_router(geocoding.router, dependencies=_protegido)
api_router.include_router(matrix.router, dependencies=_protegido)