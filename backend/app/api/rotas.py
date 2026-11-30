from datetime import UTC, date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_session
from app.models import (
    Deposito,
    Entrega,
    EntregaStatus,
    Parada,
    ParadaStatus,
    Rota,
    Veiculo,
)
from app.schemas import (
    OptimizationDelivery,
    OptimizationLocation,
    OptimizationRequest,
    OptimizationVehicle,
    RotaCreate,
    RotaOptimizeRequest,
    RotaResponse,
    RotaStatus,
    RotaUpdate,
    RotaWithParadasResponse,
)
from app.services import get_optimizer

router = APIRouter(prefix="/rotas", tags=["Rotas"])

_HTTP_BAD_REQUEST = 400
_HTTP_UNPROCESSABLE = 422
_HTTP_INTERNAL_ERROR = 500

_FAILURE_HTTP = {
    "invalid_input": (_HTTP_BAD_REQUEST, "Dados de entrada inválidos para otimização"),
    "infeasible": (
        _HTTP_UNPROCESSABLE,
        "Não foi possível encontrar solução viável com as restrições atuais",
    ),
    "no_solution": (
        _HTTP_UNPROCESSABLE,
        "A busca foi encerrada sem encontrar uma solução",
    ),
    "timeout": (
        _HTTP_UNPROCESSABLE,
        "A busca atingiu o limite de tempo sem encontrar uma solução",
    ),
    "invalid_model": (_HTTP_INTERNAL_ERROR, "Modelo de otimização inválido"),
}
_DEFAULT_FAILURE = (
    _HTTP_UNPROCESSABLE,
    "Não foi possível encontrar solução viável com as restrições atuais",
)

STATUS_ELEGIVEIS_OTIMIZACAO = frozenset(
    {EntregaStatus.PENDENTE, EntregaStatus.ATRIBUIDA}
)
"""Somente entregas em planejamento entram na otimização.

Estados operacionais (EM_ROTA, ENTREGUE, FALHA) e CANCELADA são preservados:
a entrega não vai ao solver nem volta a ATRIBUIDA. Para reotimizar uma entrega
em estado operacional, retorne-a explicitamente a PENDENTE via PUT /entregas.
"""

STATUS_PRESERVADOS_EXCLUSAO_ROTA = frozenset(
    {EntregaStatus.ENTREGUE, EntregaStatus.FALHA, EntregaStatus.CANCELADA}
)
"""Baixas que sobrevivem à exclusão da rota (issue #39).

EM_ROTA volta a PENDENTE: a rota deixou de existir, então a saída para
entrega perde o sentido. ENTREGUE, FALHA e CANCELADA são histórico do
pedido e não podem ser revertidos pela exclusão.
"""


def _hhmm(value: time | None) -> str | None:
    return value.strftime("%H:%M") if value is not None else None


@router.post("", response_model=RotaResponse, status_code=status.HTTP_201_CREATED)
async def create_rota(
    rota: RotaCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RotaResponse:
    deposito = await session.get(Deposito, rota.deposito_id)
    if not deposito:
        raise HTTPException(status_code=404, detail="Depósito não encontrado")

    if rota.veiculo_id:
        veiculo = await session.get(Veiculo, rota.veiculo_id)
        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado")

    if rota.entrega_ids:
        entregas = await session.execute(
            select(Entrega).where(Entrega.id.in_(rota.entrega_ids))
        )
        entregas_list = list(entregas.scalars().all())
        if len(entregas_list) != len(rota.entrega_ids):
            raise HTTPException(
                status_code=404, detail="Uma ou mais entregas não encontradas"
            )

    db_rota = Rota(
        nome=rota.nome,
        data=rota.data,
        deposito_id=rota.deposito_id,
        veiculo_id=rota.veiculo_id,
    )
    session.add(db_rota)
    await session.flush()

    if rota.entrega_ids:
        for entrega in entregas_list:
            entrega.rota_id = db_rota.id
            entrega.status = EntregaStatus.ATRIBUIDA

    await session.commit()
    await session.refresh(db_rota)
    return db_rota


@router.get("", response_model=list[RotaResponse])
async def list_rotas(
    session: Annotated[AsyncSession, Depends(get_session)],
    data: Annotated[str | None, Query()] = None,
    status: Annotated[RotaStatus | None, Query()] = None,
    veiculo_id: Annotated[int | None, Query()] = None,
) -> list[RotaResponse]:
    stmt = select(Rota).order_by(Rota.data.desc(), Rota.created_at.desc())
    if data:
        stmt = stmt.where(Rota.data == date.fromisoformat(data))
    if status is not None:
        stmt = stmt.where(Rota.status == status)
    if veiculo_id is not None:
        stmt = stmt.where(Rota.veiculo_id == veiculo_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.get("/{rota_id}", response_model=RotaWithParadasResponse)
async def get_rota(
    rota_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RotaWithParadasResponse:
    stmt = (
        select(Rota)
        .options(selectinload(Rota.paradas), selectinload(Rota.entregas))
        .where(Rota.id == rota_id)
    )
    result = await session.execute(stmt)
    rota = result.scalar_one_or_none()
    if not rota:
        raise HTTPException(status_code=404, detail="Rota não encontrada")
    return rota


@router.put("/{rota_id}", response_model=RotaResponse)
async def update_rota(
    rota_id: int,
    rota_update: RotaUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RotaResponse:
    rota = await session.get(Rota, rota_id)
    if not rota:
        raise HTTPException(status_code=404, detail="Rota não encontrada")

    update_data = rota_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(rota, field, value)

    await session.commit()
    await session.refresh(rota)
    return rota


async def _vincular_entregas_em_rota_vazia(
    session: AsyncSession,
    rota: Rota,
    entrega_ids: list[int],
) -> None:
    """Vincula novas entregas em rota sem paradas ativas antes do solver."""
    entregas_ativas = [
        e
        for e in rota.entregas
        if e.status
        in (EntregaStatus.PENDENTE, EntregaStatus.ATRIBUIDA, EntregaStatus.EM_ROTA)
    ]
    if entregas_ativas:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Rota já possui entregas ativas vinculadas; não é permitido "
                "substituir paradas via entrega_ids"
            ),
        )

    ids_unicos = list(dict.fromkeys(entrega_ids))
    if not ids_unicos:
        return

    res_novas = await session.execute(
        select(Entrega).where(Entrega.id.in_(ids_unicos))
    )
    novas_entregas = list(res_novas.scalars().all())
    if len(novas_entregas) != len(ids_unicos):
        raise HTTPException(
            status_code=404, detail="Uma ou mais entregas não encontradas"
        )
    for nova in novas_entregas:
        if nova.status not in STATUS_ELEGIVEIS_OTIMIZACAO:
            raise HTTPException(
                status_code=422,
                detail=f"Entrega {nova.id} não está elegível para otimização",
            )
        if nova.rota_id is not None and nova.rota_id != rota.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Entrega {nova.id} já está vinculada a outra rota",
            )
        nova.rota_id = rota.id
        nova.status = EntregaStatus.ATRIBUIDA
        if nova not in rota.entregas:
            rota.entregas.append(nova)


@router.post("/{rota_id}/otimizar", response_model=RotaWithParadasResponse)
async def otimizar_rota(
    rota_id: int,
    optimize_req: RotaOptimizeRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RotaWithParadasResponse:
    stmt = (
        select(Rota)
        .options(
            selectinload(Rota.entregas),
            selectinload(Rota.deposito),
            selectinload(Rota.veiculo),
        )
        .where(Rota.id == rota_id)
    )
    result = await session.execute(stmt)
    rota = result.scalar_one_or_none()
    if not rota:
        raise HTTPException(status_code=404, detail="Rota não encontrada")

    if optimize_req.entrega_ids is not None:
        await _vincular_entregas_em_rota_vazia(session, rota, optimize_req.entrega_ids)

    if not rota.entregas:
        raise HTTPException(
            status_code=400, detail="Rota não possui entregas para otimizar"
        )

    entregas_elegiveis = [
        entrega
        for entrega in rota.entregas
        if entrega.status in STATUS_ELEGIVEIS_OTIMIZACAO
    ]
    if not entregas_elegiveis:
        raise HTTPException(
            status_code=400,
            detail="Rota não possui entregas elegíveis para otimização",
        )

    if not rota.veiculo:
        raise HTTPException(
            status_code=400, detail="Rota não possui veículo atribuído"
        )

    depot_loc = OptimizationLocation(
        latitude=rota.deposito.latitude,
        longitude=rota.deposito.longitude,
        address=rota.deposito.endereco,
    )

    vehicles = [OptimizationVehicle(id=rota.veiculo.id, capacity=rota.veiculo.capacidade)]

    deliveries = [
        OptimizationDelivery(
            id=entrega.id,
            demand=entrega.demanda,
            location=OptimizationLocation(
                latitude=entrega.latitude,
                longitude=entrega.longitude,
                address=entrega.endereco,
            ),
            time_window_start=_hhmm(entrega.janela_inicio),
            time_window_end=_hhmm(entrega.janela_fim),
        )
        for entrega in entregas_elegiveis
    ]

    opt_request = OptimizationRequest(
        depot=depot_loc,
        vehicles=vehicles,
        deliveries=deliveries,
        options=optimize_req,
    )

    opt_response = get_optimizer().solve(opt_request)

    if opt_response.status != "feasible" or not opt_response.routes:
        code, detail = _FAILURE_HTTP.get(opt_response.status, _DEFAULT_FAILURE)
        raise HTTPException(status_code=code, detail=opt_response.message or detail)

    await session.execute(
        Parada.__table__.delete().where(Parada.rota_id == rota.id)
    )

    for route_result in opt_response.routes:
        for stop in route_result.stops:
            entrega = None
            if stop.delivery_id is not None:
                entrega = await session.get(Entrega, stop.delivery_id)

            parada = Parada(
                rota_id=rota.id,
                entrega_id=stop.delivery_id,
                deposito_id=rota.deposito_id if stop.delivery_id is None else None,
                ordem=stop.sequence,
                endereco=stop.location.address or "",
                latitude=stop.location.latitude,
                longitude=stop.location.longitude,
                demanda=entrega.demanda if entrega else 0,
                janela_inicio=entrega.janela_inicio if entrega else None,
                janela_fim=entrega.janela_fim if entrega else None,
                chegada_prevista=(
                    time.fromisoformat(stop.arrival_time)
                    if stop.arrival_time
                    else None
                ),
                saida_prevista=(
                    time.fromisoformat(stop.departure_time)
                    if stop.departure_time
                    else None
                ),
                tempo_servico_min=8,
                status=ParadaStatus.PENDENTE,
            )
            session.add(parada)

            if entrega:
                entrega.parada_ordem = stop.sequence
                entrega.status = EntregaStatus.ATRIBUIDA

    # Entregas fora do novo plano (canceladas, concluídas etc.) mantêm o
    # status; só o vínculo com a parada removida é limpo.
    for entrega in rota.entregas:
        if entrega.status not in STATUS_ELEGIVEIS_OTIMIZACAO:
            entrega.parada_ordem = None

    rota.status = RotaStatus.OTIMIZADA
    rota.distancia_total_km = sum(r.total_distance_km for r in opt_response.routes)
    rota.tempo_total_min = sum(r.total_duration_min for r in opt_response.routes)
    rota.otimizada_em = datetime.now(UTC).replace(tzinfo=None)
    rota.veiculo_id = opt_response.routes[0].vehicle_id

    await session.commit()
    await session.refresh(rota)

    stmt = (
        select(Rota)
        .options(selectinload(Rota.paradas), selectinload(Rota.entregas))
        .where(Rota.id == rota_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


@router.delete("/{rota_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rota(
    rota_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    rota = await session.get(Rota, rota_id)
    if not rota:
        raise HTTPException(status_code=404, detail="Rota não encontrada")

    entregas = await session.execute(
        select(Entrega).where(Entrega.rota_id == rota_id)
    )
    for entrega in entregas.scalars().all():
        entrega.rota_id = None
        entrega.parada_ordem = None
        # Baixas e cancelamentos são histórico (issue #39): excluir a rota
        # não pode reverter ENTREGUE, FALHA ou CANCELADA para PENDENTE —
        # isso recolocaria no planejamento pedidos já concluídos.
        if entrega.status not in STATUS_PRESERVADOS_EXCLUSAO_ROTA:
            entrega.status_anterior = entrega.status
            entrega.status = EntregaStatus.PENDENTE

    await session.delete(rota)
    await session.commit()


@router.get("/{rota_id}/mapa")
async def get_rota_mapa(
    rota_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict:
    stmt = (
        select(Rota)
        .options(selectinload(Rota.paradas))
        .where(Rota.id == rota_id)
    )
    result = await session.execute(stmt)
    rota = result.scalar_one_or_none()
    if not rota:
        raise HTTPException(status_code=404, detail="Rota não encontrada")

    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [parada.longitude, parada.latitude],
            },
            "properties": {
                "ordem": parada.ordem,
                "endereco": parada.endereco,
                "tipo": "deposito" if parada.entrega_id is None else "entrega",
                "entrega_id": parada.entrega_id,
                "status": parada.status.value,
            },
        }
        for parada in sorted(rota.paradas, key=lambda p: p.ordem)
    ]

    coordinates = [
        [p.longitude, p.latitude]
        for p in sorted(rota.paradas, key=lambda p: p.ordem)
    ]
    features.append(
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": coordinates,
            },
            "properties": {
                "rota_id": rota.id,
                "distancia_km": rota.distancia_total_km,
                "tempo_min": rota.tempo_total_min,
            },
        }
    )

    return {
        "type": "FeatureCollection",
        "features": features,
    }