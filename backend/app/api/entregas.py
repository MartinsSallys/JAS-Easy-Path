from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models import Entrega, Parada, Rota, RotaStatus
from app.schemas import (
    EntregaBatchCreate,
    EntregaCreate,
    EntregaResponse,
    EntregaStatus,
    EntregaUpdate,
)

router = APIRouter(prefix="/entregas", tags=["Entregas"])

_CAMPOS_CADASTRAIS = frozenset(
    {
        "pedido_id",
        "endereco",
        "latitude",
        "longitude",
        "demanda",
        "janela_inicio",
        "janela_fim",
    }
)
"""Campos que alimentam o plano da rota (issue #30). Alterá-los com a entrega
vinculada deixaria paradas e horários calculados divergentes do cadastro, então
a API os rejeita enquanto `rota_id` estiver preenchido. `status` e
`observacoes` permanecem editáveis: são o fluxo operacional que conclui a
entrega ou registra a falha."""


def _conflito_pedido(conflitos: list[dict[str, Any]], acao: str) -> HTTPException:
    """409 com a lista de códigos em conflito (issue #49). HTTPException passa
    pelo CORSMiddleware — diferente do IntegrityError, que escapava para o
    ServerErrorMiddleware e respondia 500 sem Access-Control-Allow-Origin."""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "message": (
                f"{len(conflitos)} código(s) de pedido já cadastrado(s) ou "
                f"repetido(s). Nenhuma entrega foi {acao}."
            ),
            "conflitos": conflitos,
        },
    )


async def _pedidos_ja_cadastrados(session: AsyncSession, pedido_ids: set[str]) -> set[str]:
    if not pedido_ids:
        return set()
    result = await session.execute(
        select(Entrega.pedido_id).where(Entrega.pedido_id.in_(pedido_ids))
    )
    return set(result.scalars().all())


async def _finalizar_rota_se_encerrada(session: AsyncSession, rota_id: int) -> None:
    """Marca a rota como CONCLUIDA quando não resta nenhuma entrega ativa
    nela — o painel e a área do entregador voltam ao standby em vez de
    continuar exibindo a rota encerrada."""
    restantes = await session.execute(
        select(Entrega.id)
        .where(
            Entrega.rota_id == rota_id,
            Entrega.status.in_(
                (
                    EntregaStatus.PENDENTE,
                    EntregaStatus.ATRIBUIDA,
                    EntregaStatus.EM_ROTA,
                )
            ),
        )
        .limit(1)
    )
    if restantes.scalar_one_or_none() is not None:
        return
    rota = await session.get(Rota, rota_id)
    # Só rotas com plano em curso fecham: RASCUNHO continua rascunho (issue
    # #41) e CANCELADA já é estado final por outro caminho.
    if rota is not None and rota.status in (
        RotaStatus.OTIMIZADA,
        RotaStatus.EM_ANDAMENTO,
    ):
        rota.status = RotaStatus.CONCLUIDA


@router.post("", response_model=EntregaResponse, status_code=status.HTTP_201_CREATED)
async def create_entrega(
    entrega: EntregaCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EntregaResponse:
    if entrega.pedido_id in await _pedidos_ja_cadastrados(session, {entrega.pedido_id}):
        raise _conflito_pedido(
            [
                {
                    "indice": 0,
                    "pedido_id": entrega.pedido_id,
                    "motivo": "ja_cadastrado",
                }
            ],
            acao="cadastrada",
        )

    db_entrega = Entrega(**entrega.model_dump())
    session.add(db_entrega)
    try:
        await session.commit()
    except IntegrityError:
        # Cobre a corrida entre a checagem acima e o insert (issue #49).
        await session.rollback()
        raise _conflito_pedido(
            [
                {
                    "indice": 0,
                    "pedido_id": entrega.pedido_id,
                    "motivo": "ja_cadastrado",
                }
            ],
            acao="cadastrada",
        ) from None
    await session.refresh(db_entrega)
    return db_entrega


@router.post("/batch", response_model=list[EntregaResponse], status_code=status.HTTP_201_CREATED)
async def create_entregas_batch(
    batch: EntregaBatchCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[EntregaResponse]:
    # Valida o lote inteiro antes de inserir: pedido_id repetido dentro do
    # arquivo ou já cadastrado rejeita tudo — o lote continua atômico e
    # cancelar a entrega NÃO libera o código para reuso (issue #36).
    vistos: dict[str, int] = {}
    for indice, item in enumerate(batch.entregas):
        vistos.setdefault(item.pedido_id, indice)

    cadastrados = await _pedidos_ja_cadastrados(session, set(vistos))
    conflitos = [
        {
            "indice": indice,
            "pedido_id": item.pedido_id,
            "motivo": ("ja_cadastrado" if item.pedido_id in cadastrados else "repetido_no_lote"),
        }
        for indice, item in enumerate(batch.entregas)
        if item.pedido_id in cadastrados or vistos[item.pedido_id] != indice
    ]
    if conflitos:
        raise _conflito_pedido(conflitos, acao="importada")

    db_entregas = [Entrega(**e.model_dump()) for e in batch.entregas]
    session.add_all(db_entregas)
    try:
        await session.commit()
    except IntegrityError:
        # Corrida entre a checagem e o insert: após o rollback a sessão volta
        # a responder, então recalcula quais códigos já existem (issue #49).
        await session.rollback()
        cadastrados = await _pedidos_ja_cadastrados(session, set(vistos))
        raise _conflito_pedido(
            [
                {
                    "indice": indice,
                    "pedido_id": item.pedido_id,
                    "motivo": "ja_cadastrado",
                }
                for indice, item in enumerate(batch.entregas)
                if item.pedido_id in cadastrados
            ],
            acao="importada",
        ) from None
    for e in db_entregas:
        await session.refresh(e)
    return db_entregas


@router.get("", response_model=list[EntregaResponse])
async def list_entregas(
    session: Annotated[AsyncSession, Depends(get_session)],
    status: Annotated[EntregaStatus | None, Query()] = None,
    rota_id: Annotated[int | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EntregaResponse]:
    stmt = select(Entrega).order_by(Entrega.created_at.desc())
    if status is not None:
        stmt = stmt.where(Entrega.status == status)
    if rota_id is not None:
        stmt = stmt.where(Entrega.rota_id == rota_id)
    stmt = stmt.limit(limit).offset(offset)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.get("/{entrega_id}", response_model=EntregaResponse)
async def get_entrega(
    entrega_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EntregaResponse:
    entrega = await session.get(Entrega, entrega_id)
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega não encontrada")
    return entrega


@router.put("/{entrega_id}", response_model=EntregaResponse)
async def update_entrega(
    entrega_id: int,
    entrega_update: EntregaUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EntregaResponse:
    entrega = await session.get(Entrega, entrega_id)
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega não encontrada")

    update_data = entrega_update.model_dump(exclude_unset=True)

    # A validação usa o estado persistido (não o GET prévio do frontend) e só
    # rejeita quando o valor realmente muda: reenviar o valor atual não é
    # alteração e não pode travar a atualização de status operacional.
    if entrega.rota_id is not None:
        campos_alterados = sorted(
            campo
            for campo, valor in update_data.items()
            if campo in _CAMPOS_CADASTRAIS and valor != getattr(entrega, campo)
        )
        if campos_alterados:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Entrega vinculada a uma rota não aceita alteração cadastral "
                    f"({', '.join(campos_alterados)}): cancele a entrega ou "
                    "remova-a da rota antes de editar"
                ),
            )

    novo_status = update_data.get("status")
    if novo_status is not None and novo_status != entrega.status:
        # Registra a última transição para preservar o histórico (issue #32).
        entrega.status_anterior = entrega.status
    for field, value in update_data.items():
        setattr(entrega, field, value)

    if (entrega.janela_inicio is None) != (entrega.janela_fim is None):
        raise HTTPException(
            status_code=422,
            detail="janela_inicio e janela_fim devem ser informados juntos",
        )

    # Última entrega ativa encerrada (entregue, falha ou cancelada) finaliza
    # a rota: a visualização volta ao standby nas duas telas.
    if entrega.rota_id is not None and entrega.status in (
        EntregaStatus.ENTREGUE,
        EntregaStatus.FALHA,
        EntregaStatus.CANCELADA,
    ):
        await _finalizar_rota_se_encerrada(session, entrega.rota_id)

    await session.commit()
    await session.refresh(entrega)
    return entrega


@router.delete("/{entrega_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entrega(
    entrega_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    entrega = await session.get(Entrega, entrega_id)
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega não encontrada")

    # FALHA pode ser cancelada (issue #32): o motivo da ocorrência fica
    # preservado em `observacoes` e `status_anterior` registra a transição
    # FALHA -> CANCELADA. Só EM_ROTA e ENTREGUE continuam bloqueadas.
    if entrega.status in (EntregaStatus.EM_ROTA, EntregaStatus.ENTREGUE):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Entrega em andamento ou concluída não pode ser excluída — "
                "faz parte do histórico da rota"
            ),
        )

    rota_id = entrega.rota_id
    entrega.status_anterior = entrega.status
    entrega.status = EntregaStatus.CANCELADA
    entrega.parada_ordem = None
    # Remove a parada do plano otimizado: sem isso a rota continuaria
    # exibindo uma parada de entrega cancelada até a próxima reotimização.
    await session.execute(
        Parada.__table__.delete().where(Parada.entrega_id == entrega.id)
    )

    # Issue #41: se a rota ficou sem nenhuma parada de entrega, limpa paradas
    # residuais (ex.: depósito) e zera distância/duração antigas.
    if rota_id is not None:
        restante = await session.execute(
            select(Parada.id)
            .where(Parada.rota_id == rota_id, Parada.entrega_id.is_not(None))
            .limit(1)
        )
        if restante.scalar_one_or_none() is None:
            await session.execute(
                Parada.__table__.delete().where(Parada.rota_id == rota_id)
            )
            rota = await session.get(Rota, rota_id)
            if rota is not None:
                rota.distancia_total_km = 0.0
                rota.tempo_total_min = 0
                rota.status = RotaStatus.RASCUNHO
                rota.otimizada_em = None
        else:
            # A rota ainda tem paradas mas pode não ter mais nenhuma entrega
            # ativa — nesse caso ela encerra como CONCLUIDA (standby).
            await _finalizar_rota_se_encerrada(session, rota_id)

    await session.commit()
