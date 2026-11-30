# Comparação da rota de demonstração

Distância da ordem de cadastro × sequência gerada pelo solver real, para o CSV [`pedidos-teresina.csv`](pedidos-teresina.csv).

A comparação se refere apenas aos cinco pedidos do CSV. Os totais do **Resumo do dia** somam todo o banco da demo, inclusive pedidos de testes anteriores, e não são resultado deste cenário.

> **Estimativas em linha reta.** As distâncias somam trechos retos (Haversine) entre as coordenadas, a mesma matriz usada hoje pela aplicação. O percurso real pelas ruas é maior e pode mudar a comparação. As durações supõem ~30 km/h constantes e 8 minutos por parada, sem trânsito. O cenário é fictício: o resultado não mede uma operação real nem promete economia.

## Cenário

- **Pedidos:** as 5 linhas do CSV (nomes inventados, locais públicos de Teresina-PI), com demanda 1 e janela em branco, ou seja, 08:00–18:00.
- **Depósito:** *CD Ficticio Neon* (-5,09; -42,80), cadastrado no banco da demo, no Centro de Teresina. A rota sai dele e volta para ele.
- **Veículo:** van TST1A23, com capacidade para 15 pedidos.
- **Regras do motor:** 8 minutos de atendimento concluídos dentro da janela; saída e retorno dentro do expediente 08:00–18:00.

## Como foi calculado

[`scripts/comparar_rota_demo.py`](../../scripts/comparar_rota_demo.py) usa as mesmas entradas do site:

1. Geocodifica o CSV com `POST /geocoding/batch` da API publicada (o endpoint da importação) e usa o primeiro resultado. Depois confere cada coordenada com `POST /geocoding/reverse`: os 5 pontos ficaram em Teresina, Piauí.
2. Lê o primeiro depósito e o primeiro veículo ativos, como o site.
3. Monta a matriz com o `HaversineMatrixProvider` do backend e resolve com o `RouteEngineAdapter` (route_engine + OR-Tools), com o mesmo limite de 5 s que o site envia.
4. Soma a ordem de cadastro na mesma matriz, incluindo saída e retorno ao depósito, e confere capacidade, janelas e expediente das duas sequências.

O resultado completo, com coordenadas e horários, está em [`comparacao-rota.json`](comparacao-rota.json).

## Resultado

| | Ordem de cadastro (linhas do CSV) | Sequência do solver |
| --- | --- | --- |
| Sequência | Depósito → TER-1001 → TER-1002 → TER-1003 → TER-1004 → TER-1005 → Depósito | Depósito → TER-1002 → TER-1001 → TER-1004 → TER-1003 → TER-1005 → Depósito |
| Distância (com saída e retorno) | **24,840 km** | **22,204 km** |
| Carga / capacidade | 5 / 15 ✔ | 5 / 15 ✔ |
| Atendimentos | 08:03, 08:13, 08:26, 08:48, 09:16 ✔ | 08:03, 08:13, 08:35, 08:57, 09:12 ✔ |
| Retorno ao depósito | 09:30 ✔ | 09:26 ✔ |

**Diferença: 2,636 km a menos com a sequência do solver (redução de 10,6% em relação à ordem de cadastro).** As duas sequências respeitam a capacidade, as janelas e o expediente.

A redução depende da ordem em que os pedidos foram cadastrados. Com 5 pedidos existem 120 ordens possíveis:

- a mais curta tem 22,204 km, a mesma do solver (conferido testando todas);
- a mediana tem 24,835 km;
- a mais longa tem 27,851 km.

A ordem das linhas do CSV fica na mediana (60 das 120 ordens são mais curtas). Ela foi escolhida para representar uma ordem de chegada típica, não a pior. Em relação à pior ordem a redução seria de 20,3%. Se o cadastro já estivesse na melhor ordem, seria de 0%.

## Conferência no site publicado

Em 30/11/2026 o CSV foi importado em https://jas-easy-path.pages.dev e a rota foi gerada com **Gerar primeira rota**. O site mostrou a mesma sequência (TER-1002 → TER-1001 → TER-1004 → TER-1003 → TER-1005) e **22,2 km · 86 min**, com saída às 08:00 e retorno às 09:26. Os pedidos e a rota desse teste foram removidos depois.

Para recalcular (a partir da raiz, com as dependências do backend instaladas):

```bash
PYTHONPATH="backend:route_engine" python scripts/comparar_rota_demo.py
```
