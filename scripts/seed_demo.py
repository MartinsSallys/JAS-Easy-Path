"""Semeia dados fictícios para a demonstração do JAS Easy Path via API HTTP.

Cria (reutilizando o que já existe, sem duplicar):

1. Um depósito ativo ("CD Fictício Demo") e um veículo ativo ("DEM0A00").
2. Entregas fictícias ``DEMO-SEED-*`` com coordenadas fixas de Teresina-PI.
3. Uma rota para o dia da operação vinculando as entregas PENDENTE.
4. Opcionalmente otimiza a rota (``--optimize``).

Regra de data da rota (IMPORTANTE):
    ``rota.data`` é o **dia da operação no fuso do motorista**
    (``America/Fortaleza``, UTC-3) — a mesma data que o frontend usa em
    ``todayIsoDate()`` (data local do navegador). NUNCA a data UTC do
    servidor: depois das 21h em Fortaleza já virou o dia seguinte em UTC,
    e uma rota cadastrada com a data UTC ficaria invisível para o app até
    meia-noite local. Foi o que aconteceu na demo de 29/11/2026.

Outros pontos que preenchem ``rota.data`` automaticamente:
    - ``apps/frontend/src/services/routeService.ts``: ``todayIsoDate()``
      (data local do navegador) — correto por definição.
    - Backend: ``rota.data`` é obrigatório em ``RotaCreate`` e não tem
      default — quem chama a API decide a data.

Execução (a partir da raiz do repositório):

    # API local (padrão)
    python scripts/seed_demo.py --optimize

    # API publicada
    JAS_API_URL=https://jas-easy-path-api.onrender.com/api/v1 \
        python scripts/seed_demo.py --optimize

    # Forçar uma data específica (teste/simulação)
    python scripts/seed_demo.py --date 2026-11-29
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

OPERATION_TZ = ZoneInfo("America/Fortaleza")

DEFAULT_DEPOSITO = {
    "nome": "CD Fictício Demo",
    "endereco": "Rua Exemplo, 100 - Teresina, PI",
    "latitude": -5.0892,
    "longitude": -42.8019,
}

DEFAULT_VEICULO = {
    "placa": "DEM0A00",
    "tipo": "VAN",
    "capacidade": 15,
}

DEMO_ENTREGAS = [
    {
        "pedido_id": "DEMO-SEED-001",
        "endereco": "Avenida Frei Serafim, 2000 - Teresina, PI",
        "latitude": -5.0856952,
        "longitude": -42.8015647,
        "demanda": 1,
        "observacoes": "cliente fictício (seed)",
    },
    {
        "pedido_id": "DEMO-SEED-002",
        "endereco": "Avenida Maranhão, 1200 - Teresina, PI",
        "latitude": -5.1250084,
        "longitude": -42.813773,
        "demanda": 1,
        "observacoes": "cliente fictício (seed)",
    },
    {
        "pedido_id": "DEMO-SEED-003",
        "endereco": "Avenida Jóquei Clube, 500 - Teresina, PI",
        "latitude": -5.0768,
        "longitude": -42.7869,
        "demanda": 1,
        "observacoes": "cliente fictício (seed)",
    },
]

STATUS_TERMINAIS = {"ENTREGUE", "FALHA", "CANCELADA"}
STATUS_REUSAVEIS = {"PENDENTE", "ATRIBUIDA"}


def operation_day(now: datetime | None = None) -> date:
    """Dia da operação no fuso America/Fortaleza (mesma regra do frontend).

    Aceita um ``datetime`` UTC para testes da virada de dia: às 21h em
    Fortaleza já é o dia seguinte em UTC, mas o app deve continuar
    enxergando a rota do dia local.
    """
    if now is None:
        return datetime.now(OPERATION_TZ).date()
    if now.tzinfo is None:
        raise ValueError("now precisa ser timezone-aware (use UTC)")
    return now.astimezone(OPERATION_TZ).date()


class ApiClient:
    def __init__(self, base_url: str, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def request(
        self, method: str, path: str, body: dict | None = None
    ) -> tuple[int, object]:
        req = urllib.request.Request(self.base_url + path, method=method)
        data = None
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        if body is not None:
            req.add_header("Content-Type", "application/json")
            data = json.dumps(body).encode()
        try:
            with urllib.request.urlopen(req, data, timeout=90) as resp:
                raw = resp.read()
                return resp.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                payload = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                payload = raw.decode(errors="replace")
            return e.code, payload

    def get(self, path: str) -> list | dict:
        status, payload = self.request("GET", path)
        if status >= 400:
            raise RuntimeError(f"GET {path} → {status}: {payload}")
        return payload  # type: ignore[return-value]


def ensure_deposito(api: ApiClient) -> dict:
    ativos = [d for d in api.get("/depositos") if d.get("ativo", True)]
    if ativos:
        print(f"depósito reutilizado: id={ativos[0]['id']} {ativos[0]['nome']}")
        return ativos[0]
    status, dep = api.request("POST", "/depositos", DEFAULT_DEPOSITO)
    if status >= 400:
        raise RuntimeError(f"POST /depositos → {status}: {dep}")
    print(f"depósito criado: id={dep['id']} {dep['nome']}")
    return dep


def ensure_veiculo(api: ApiClient) -> dict:
    ativos = [v for v in api.get("/veiculos") if v.get("ativo", True)]
    if ativos:
        print(f"veículo reutilizado: id={ativos[0]['id']} {ativos[0]['placa']}")
        return ativos[0]
    status, vei = api.request("POST", "/veiculos", DEFAULT_VEICULO)
    if status >= 400:
        raise RuntimeError(f"POST /veiculos → {status}: {vei}")
    print(f"veículo criado: id={vei['id']} {vei['placa']}")
    return vei


def ensure_entregas(api: ApiClient) -> list[dict]:
    existentes = {e["pedido_id"]: e for e in api.get("/entregas?limit=500")}
    entregas: list[dict] = []
    for demo in DEMO_ENTREGAS:
        atual = existentes.get(demo["pedido_id"])
        if atual is not None:
            if atual["status"] in STATUS_TERMINAIS:
                print(
                    f"entrega {demo['pedido_id']} já existe com status "
                    f"{atual['status']} — não reutilizada na nova rota"
                )
                continue
            print(
                f"entrega reutilizada: id={atual['id']} "
                f"{demo['pedido_id']} ({atual['status']})"
            )
            entregas.append(atual)
            continue
        status, ent = api.request("POST", "/entregas", demo)
        if status >= 400:
            raise RuntimeError(
                f"POST /entregas ({demo['pedido_id']}) → {status}: {ent}"
            )
        print(f"entrega criada: id={ent['id']} {demo['pedido_id']}")
        entregas.append(ent)
    return entregas


def ensure_rota(
    api: ApiClient, deposito: dict, veiculo: dict, entregas: list[dict], dia: date
) -> dict:
    rotas_hoje = [
        r for r in api.get(f"/rotas?data={dia.isoformat()}")
        if r["status"] != "CANCELADA"
    ]
    if rotas_hoje:
        rota = rotas_hoje[0]
        novas = [
            e["id"] for e in entregas
            if e["status"] == "PENDENTE" and e["rota_id"] is None
        ]
        if novas:
            vinculadas = api.get(f"/entregas?rota_id={rota['id']}&limit=500")
            # A API de listagem pode não filtrar rota_id: confira o vínculo.
            ativas = [
                e for e in vinculadas
                if e["rota_id"] == rota["id"]
                and e["status"] in {"PENDENTE", "ATRIBUIDA", "EM_ROTA"}
            ]
            if ativas:
                raise RuntimeError(
                    "a rota do dia já tem entregas ativas; os novos pedidos "
                    "continuam pendentes sem vínculo. Conclua o planejamento "
                    "existente antes de incorporar esses pedidos."
                )
            # O backend só persiste o vínculo se a otimização tiver sucesso.
            return optimize_rota(api, rota, novas)
        print(
            f"rota do dia reutilizada: id={rota['id']} {rota['nome']} "
            f"({rota['status']})"
        )
        return rota

    elegiveis = [
        e for e in entregas
        if e["status"] in STATUS_REUSAVEIS and e["rota_id"] is None
    ]
    if not elegiveis:
        raise RuntimeError(
            "nenhuma entrega elegível para a rota (todas vinculadas ou "
            "com status terminal)"
        )

    status, rota = api.request(
        "POST",
        "/rotas",
        {
            "nome": f"Rota Demo {dia.isoformat()}",
            "data": dia.isoformat(),
            "deposito_id": deposito["id"],
            "veiculo_id": veiculo["id"],
            "entrega_ids": [e["id"] for e in elegiveis],
        },
    )
    if status >= 400:
        raise RuntimeError(f"POST /rotas → {status}: {rota}")
    print(f"rota criada: id={rota['id']} data={rota['data']} ({rota['status']})")
    return rota


def optimize_rota(
    api: ApiClient, rota: dict, entrega_ids: list[int] | None = None
) -> dict:
    payload = {
        "minimize": "distance", "time_limit_seconds": 30,
        "allow_unassigned": False,
    }
    if entrega_ids is not None:
        payload["entrega_ids"] = entrega_ids
    status, otimizada = api.request(
        "POST", f"/rotas/{rota['id']}/otimizar", payload,
    )
    if status >= 400:
        raise RuntimeError(
            f"POST /rotas/{rota['id']}/otimizar → {status}: {otimizada}"
        )
    print(
        f"rota otimizada: {otimizada['status']} | "
        f"{otimizada.get('distancia_total_km')} km | "
        f"{otimizada.get('tempo_total_min')} min | "
        f"{len(otimizada.get('paradas', []))} paradas"
    )
    return otimizada


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--api-url",
        default=os.environ.get("JAS_API_URL", "http://localhost:8000/api/v1"),
        help="URL base da API incluindo /api/v1 (env JAS_API_URL)",
    )
    parser.add_argument(
        "--date",
        help="força a data da rota (YYYY-MM-DD); padrão: dia da operação "
             "em America/Fortaleza",
    )
    parser.add_argument(
        "--optimize", action="store_true",
        help="executa POST /rotas/{id}/otimizar após criar/reutilizar a rota",
    )
    args = parser.parse_args()

    dia = date.fromisoformat(args.date) if args.date else operation_day()

    # A API exige sessão (login por código de e-mail). Opções:
    #   JAS_API_TOKEN   — token Bearer já emitido por POST /auth/sessoes;
    #   JAS_AUTH_EMAIL + JAS_AUTH_CODIGO — o script troca por um token.
    token = os.environ.get("JAS_API_TOKEN")
    api = ApiClient(args.api_url, token=token)
    email = os.environ.get("JAS_AUTH_EMAIL")
    codigo = os.environ.get("JAS_AUTH_CODIGO")
    if not token and email and codigo:
        status, sessao = api.request(
            "POST", "/auth/sessoes",
            {"email": email, "codigo": codigo},
        )
        if status >= 400:
            raise RuntimeError(f"login falhou → {status}: {sessao}")
        api.token = sessao["token"]
        print(f"sessão iniciada para {sessao['email']}")
    elif not token:
        print(
            "aviso: sem JAS_API_TOKEN nem JAS_AUTH_EMAIL+JAS_AUTH_CODIGO — "
            "a API protegida responderá 401"
        )

    print(f"API: {api.base_url}")
    print(f"dia da operação (America/Fortaleza): {dia.isoformat()}")

    deposito = ensure_deposito(api)
    veiculo = ensure_veiculo(api)
    entregas = ensure_entregas(api)
    rota = ensure_rota(api, deposito, veiculo, entregas, dia)
    if args.optimize and rota["status"] != "OTIMIZADA":
        optimize_rota(api, rota)

    print("seed concluído")
    return 0


if __name__ == "__main__":
    sys.exit(main())
