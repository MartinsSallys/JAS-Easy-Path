"""Testes do seed da demo: regra do dia da operação (issue da demo 29/11/2026)."""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_demo.py"

_spec = importlib.util.spec_from_file_location("seed_demo", _SCRIPT)
assert _spec and _spec.loader
seed_demo = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("seed_demo", seed_demo)
_spec.loader.exec_module(seed_demo)


def test_operation_day_utc_ja_virou_mas_local_nao() -> None:
    """21h em Fortaleza já é o dia seguinte em UTC — a rota deve usar o dia local."""
    now_utc = datetime(2026, 11, 30, 0, 30, tzinfo=UTC)  # 21h30 de 29/11 em Fortaleza
    assert seed_demo.operation_day(now_utc).isoformat() == "2026-11-29"


def test_operation_day_depois_da_meia_noite_local() -> None:
    now_utc = datetime(2026, 11, 30, 4, 0, tzinfo=UTC)  # 01h00 de 30/11 em Fortaleza
    assert seed_demo.operation_day(now_utc).isoformat() == "2026-11-30"


def test_operation_day_mesmo_dia() -> None:
    now_utc = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)  # 12h00 em Fortaleza
    assert seed_demo.operation_day(now_utc).isoformat() == "2026-11-29"


def test_operation_day_exige_datetime_aware() -> None:
    with pytest.raises(ValueError):
        seed_demo.operation_day(datetime(2026, 11, 29, 15, 0))

def test_seed_demanda_unitaria() -> None:
    assert all(e["demanda"] == 1 for e in seed_demo.DEMO_ENTREGAS)


@pytest.mark.parametrize("ativa", [False, True])
def test_seed_reutiliza_rota_sem_omitir_pedido_novo(ativa: bool) -> None:
    class Api:
        def __init__(self) -> None:
            self.calls = []

        def get(self, path: str) -> list[dict]:
            if path.startswith("/rotas"):
                return [{"id": 1, "nome": "demo", "status": "RASCUNHO"}]
            return ([{"id": 9, "rota_id": 1, "status": "ATRIBUIDA"}]
                    if ativa else [])

        def request(self, method: str, path: str, body: dict) -> tuple[int, dict]:
            self.calls.append((method, path, body))
            return 200, {"id": 1, "status": "OTIMIZADA", "paradas": []}

    api = Api()
    entregas = [{"id": 2, "rota_id": None, "status": "PENDENTE"}]
    if ativa:
        with pytest.raises(RuntimeError, match="já tem entregas ativas"):
            seed_demo.ensure_rota(api, {}, {}, entregas, datetime(2026, 11, 30).date())
        assert api.calls == []
    else:
        rota = seed_demo.ensure_rota(api, {}, {}, entregas, datetime(2026, 11, 30).date())
        assert rota["id"] == 1
        assert api.calls[0][2]["entrega_ids"] == [2]
