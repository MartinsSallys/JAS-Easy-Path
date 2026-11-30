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
