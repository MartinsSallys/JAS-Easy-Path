"""Compara a ordem de cadastro do CSV de demonstração com a sequência do solver.

Usa as mesmas entradas que a aplicação usa ao importar o CSV e gerar a
primeira rota do dia:

1. Geocodificação: ``POST /geocoding/batch`` da API (o endpoint chamado pela
   importação de CSV no site), primeiro resultado de cada endereço. Cada
   coordenada é conferida com ``POST /geocoding/reverse`` (cidade e estado).
2. Depósito e veículo: primeiro depósito e primeiro veículo ativos
   (``GET /depositos?ativo=true`` e ``GET /veiculos?ativo=true``), como o
   ``routeService`` do frontend.
3. Pedidos: demanda 1 e janela vazia convertida em 08:00–18:00, como o
   ``toBackendEntregaCreateDTO`` do frontend.
4. Matriz: ``HaversineMatrixProvider`` do backend (linha reta em metros
   inteiros; duração derivada a ~30 km/h).
5. Solver: ``RouteEngineAdapter`` do backend (route_engine + OR-Tools), com o
   mesmo ``time_limit_seconds=5`` enviado pelo frontend.

A ordem de cadastro é a ordem das linhas do CSV. As duas sequências incluem
a saída e o retorno ao depósito e são conferidas contra capacidade, janelas
(8 minutos de atendimento concluídos dentro da janela) e expediente.

Execução (a partir da raiz do repositório):

    PYTHONPATH="backend:route_engine" python scripts/comparar_rota_demo.py

    # PowerShell
    $env:PYTHONPATH = "backend;route_engine"; python scripts/comparar_rota_demo.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path

from app.schemas import (
    OptimizationDelivery,
    OptimizationLocation,
    OptimizationRequest,
    OptimizationVehicle,
    RotaOptimizeRequest,
)
from app.services.optimizer import (
    OPERATING_HOURS,
    HaversineMatrixProvider,
    RouteEngineAdapter,
)

from route_engine import DELIVERY_SERVICE_DURATION_MINUTES

REPO_ROOT = Path(__file__).resolve().parent.parent
CSV_PADRAO = REPO_ROOT / "docs" / "demo" / "pedidos-teresina.csv"
RESULTADO_JSON = REPO_ROOT / "docs" / "demo" / "comparacao-rota.json"
API_PADRAO = "https://jas-easy-path-api.onrender.com/api/v1"

JANELA_PADRAO = ("08:00", "18:00")
"""Janela gravada pelo frontend quando o CSV deixa os horários em branco."""

CIDADE_ESPERADA = "Teresina"
ESTADO_ESPERADO = "Piauí"
FRONTEND_TIME_LIMIT_S = 5


def _minutos(hhmm: str) -> int:
    horas, minutos = hhmm.split(":")
    return int(horas) * 60 + int(minutos)


def _hhmm(minuto: int) -> str:
    return f"{minuto // 60:02d}:{minuto % 60:02d}"


def _api(base_url: str, metodo: str, caminho: str, corpo: object | None = None) -> object:
    dados = None if corpo is None else json.dumps(corpo).encode()
    req = urllib.request.Request(base_url + caminho, data=dados, method=metodo)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def ler_csv(caminho: Path) -> list[dict]:
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        linhas = []
        for numero, bruto in enumerate(leitor, start=2):
            linha = {k.strip().lower(): (v or "").strip() for k, v in bruto.items()}
            inicio, fim = linha.get("janela_inicio", ""), linha.get("janela_fim", "")
            if not inicio and not fim:
                inicio, fim = JANELA_PADRAO
            linhas.append(
                {
                    "linha": numero,
                    "pedido": linha["pedido"],
                    "cliente": linha["cliente"],
                    "endereco": linha["endereco"],
                    "janela": (inicio, fim),
                    "demanda": 1,
                }
            )
    return linhas


def geocodificar(base_url: str, pedidos: list[dict]) -> None:
    respostas = _api(
        base_url, "POST", "/geocoding/batch", {"enderecos": [p["endereco"] for p in pedidos]}
    )
    for pedido, resposta in zip(pedidos, respostas, strict=True):
        if not resposta["results"]:
            raise SystemExit(
                f"Linha {pedido['linha']}: endereço não encontrado: {pedido['endereco']}"
            )
        melhor = resposta["results"][0]
        reverso = _api(
            base_url,
            "POST",
            "/geocoding/reverse",
            {"latitude": melhor["latitude"], "longitude": melhor["longitude"]},
        )["results"][0]["address_components"]
        pedido["geocodificacao"] = {
            "latitude": melhor["latitude"],
            "longitude": melhor["longitude"],
            "display_name": melhor["display_name"],
            "cidade": melhor["address_components"].get("city"),
            "estado": melhor["address_components"].get("state"),
            "cidade_reverso": reverso.get("city"),
            "estado_reverso": reverso.get("state"),
        }
        geo = pedido["geocodificacao"]
        na_cidade = {geo["cidade"], geo["cidade_reverso"]} == {CIDADE_ESPERADA} and {
            geo["estado"],
            geo["estado_reverso"],
        } == {ESTADO_ESPERADO}
        geo["na_cidade_esperada"] = na_cidade
        if not na_cidade:
            raise SystemExit(
                f"Linha {pedido['linha']}: coordenada fora de {CIDADE_ESPERADA}: {geo}"
            )


def distancia_m(seq: list[int], dist: list[list[int]]) -> int:
    pontos = [0, *seq, 0]
    return sum(dist[a][b] for a, b in zip(pontos, pontos[1:], strict=False))


def conferir(seq: list[int], pedidos: list[dict], dur: list[list[int]], capacidade: int) -> dict:
    """Programa a sequência a partir da abertura do expediente e confere as restrições."""
    abertura, fechamento = (_minutos(OPERATING_HOURS[k]) for k in ("start", "end"))
    agora, anterior, carga, paradas, violacoes = abertura, 0, 0, [], []
    for indice in seq:
        pedido = pedidos[indice - 1]
        inicio_janela, fim_janela = (_minutos(h) for h in pedido["janela"])
        chegada = agora + dur[anterior][indice]
        inicio = max(chegada, inicio_janela, abertura)
        fim = inicio + DELIVERY_SERVICE_DURATION_MINUTES
        carga += pedido["demanda"]
        if fim > min(fim_janela, fechamento):
            violacoes.append(f"{pedido['pedido']} termina às {_hhmm(fim)}, após a janela")
        if carga > capacidade:
            violacoes.append(f"carga {carga} acima da capacidade {capacidade}")
        paradas.append({"pedido": pedido["pedido"], "inicio": _hhmm(inicio), "fim": _hhmm(fim)})
        agora, anterior = fim, indice
    retorno = agora + dur[anterior][0]
    if retorno > fechamento:
        violacoes.append(f"retorno às {_hhmm(retorno)}, após o expediente")
    return {
        "viavel": not violacoes,
        "violacoes": violacoes,
        "carga_total": carga,
        "capacidade": capacidade,
        "saida": _hhmm(abertura),
        "retorno": _hhmm(retorno),
        "paradas": paradas,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api-url", default=API_PADRAO, help="URL base da API com /api/v1")
    parser.add_argument("--csv", type=Path, default=CSV_PADRAO)
    parser.add_argument("--saida", type=Path, default=RESULTADO_JSON)
    args = parser.parse_args()
    base_url = args.api_url.rstrip("/")

    pedidos = ler_csv(args.csv)
    geocodificar(base_url, pedidos)
    deposito = _api(base_url, "GET", "/depositos?ativo=true")[0]
    veiculo = _api(base_url, "GET", "/veiculos?ativo=true")[0]

    deposito_loc = OptimizationLocation(
        latitude=deposito["latitude"],
        longitude=deposito["longitude"],
        address=deposito["endereco"],
    )
    entregas = [
        OptimizationDelivery(
            id=indice,
            demand=p["demanda"],
            location=OptimizationLocation(
                latitude=p["geocodificacao"]["latitude"],
                longitude=p["geocodificacao"]["longitude"],
                address=p["endereco"],
            ),
            time_window_start=p["janela"][0],
            time_window_end=p["janela"][1],
        )
        for indice, p in enumerate(pedidos, start=1)
    ]
    requisicao = OptimizationRequest(
        depot=deposito_loc,
        vehicles=[OptimizationVehicle(id=veiculo["id"], capacity=veiculo["capacidade"])],
        deliveries=entregas,
        options=RotaOptimizeRequest(
            minimize="distance", time_limit_seconds=FRONTEND_TIME_LIMIT_S, allow_unassigned=False
        ),
    )
    resposta = RouteEngineAdapter().solve(requisicao)
    if resposta.status != "feasible":
        raise SystemExit(f"Solver não encontrou solução: {resposta.status} {resposta.message}")
    rota = resposta.routes[0]

    dist, dur = HaversineMatrixProvider().build([deposito_loc, *(e.location for e in entregas)])
    cadastro = list(range(1, len(pedidos) + 1))
    solver = [s.delivery_id for s in rota.stops if s.delivery_id is not None]
    km_cadastro = distancia_m(cadastro, dist) / 1000
    km_solver = distancia_m(solver, dist) / 1000
    if round(km_solver, 2) != rota.total_distance_km:
        raise SystemExit("Distância recalculada difere da informada pelo solver")

    todas = sorted(distancia_m(list(p), dist) for p in permutations(cadastro))
    diferenca = km_cadastro - km_solver
    codigos = [p["pedido"] for p in pedidos]
    resultado = {
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "api_url": base_url,
        "csv": str(args.csv.relative_to(REPO_ROOT))
        if args.csv.is_relative_to(REPO_ROOT)
        else str(args.csv),
        "metodo": {
            "matriz": "HaversineMatrixProvider (linha reta, metros inteiros)",
            "duracao": "distância / 500 m por minuto (~30 km/h), mínimo de 1 minuto",
            "solver": f"RouteEngineAdapter (OR-Tools), time_limit_seconds={FRONTEND_TIME_LIMIT_S}",
            "expediente": OPERATING_HOURS,
            "atendimento_min": DELIVERY_SERVICE_DURATION_MINUTES,
        },
        "deposito": {k: deposito[k] for k in ("id", "nome", "endereco", "latitude", "longitude")},
        "veiculo": {k: veiculo[k] for k in ("id", "placa", "tipo", "capacidade")},
        "pedidos": pedidos,
        "ordem_cadastro": {
            "sequencia": ["Depósito", *codigos, "Depósito"],
            "distancia_km": round(km_cadastro, 3),
            "conferencia": conferir(cadastro, pedidos, dur, veiculo["capacidade"]),
        },
        "ordem_solver": {
            "sequencia": ["Depósito", *(codigos[i - 1] for i in solver), "Depósito"],
            "distancia_km": round(km_solver, 3),
            "duracao_total_min": rota.total_duration_min,
            "conferencia": conferir(solver, pedidos, dur, veiculo["capacidade"]),
        },
        "diferenca_km": round(diferenca, 3),
        "reducao_percentual": round(100 * diferenca / km_cadastro, 1),
        "todas_as_ordens": {
            "quantidade": len(todas),
            "menor_km": todas[0] / 1000,
            "maior_km": todas[-1] / 1000,
            "solver_e_a_menor": distancia_m(solver, dist) == todas[0],
            "ordens_mais_curtas_que_cadastro": sum(d < distancia_m(cadastro, dist) for d in todas),
        },
    }
    args.saida.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for nome in ("ordem_cadastro", "ordem_solver"):
        bloco = resultado[nome]
        conf = bloco["conferencia"]
        print(
            f"{nome}: {' → '.join(bloco['sequencia'])} | {bloco['distancia_km']:.3f} km | "
            f"viável={conf['viavel']} carga={conf['carga_total']}/{conf['capacidade']} "
            f"retorno={conf['retorno']}"
        )
    print(f"diferença: {resultado['diferenca_km']:.3f} km ({resultado['reducao_percentual']}%)")
    print(f"resultado salvo em {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
