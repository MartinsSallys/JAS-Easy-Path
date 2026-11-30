import Papa from "papaparse";
import type { NewDelivery, Priority } from "@/types/domain";
import { validateNewDelivery } from "./validation";

export const CSV_TEMPLATE =
  "pedido,cliente,telefone,endereco,janela_inicio,janela_fim,prioridade,observacoes\n" +
  '#2001,Maria Souza,(71) 98888-1234,"Rua das Flores, 10 - Centro",09:00,11:30,normal,Portão azul\n';

const REQUIRED_COLUMNS = ["cliente", "endereco"];

export interface CsvRow {
  line: number; 
  delivery: NewDelivery;
  errors: string[];
}

export interface CsvParseResult {
  rows: CsvRow[];
  fileError: string | null;
}

function toPriority(raw: string): Priority {
  const value = raw.trim().toLowerCase();
  if (value === "alta" || value === "high") return "high";
  if (value === "baixa" || value === "low") return "low";
  return "normal";
}

/** O Excel costuma salvar "9:00" em vez de "09:00". */
function toTime(raw: string): string {
  const value = raw.trim();
  return /^\d:\d{2}$/.test(value) ? `0${value}` : value;
}

export function parseDeliveriesCsv(text: string): CsvParseResult {
  const parsed = Papa.parse<Record<string, string>>(text, {
    header: true,
    skipEmptyLines: "greedy",
    // remove o BOM invisível que o Excel coloca no início do arquivo
    transformHeader: (header) => header.replace(/^\uFEFF/, "").trim().toLowerCase(),
  });

  const columns = parsed.meta.fields ?? [];
  const missing = REQUIRED_COLUMNS.filter((column) => !columns.includes(column));
  if (missing.length > 0) {
    return { rows: [], fileError: `Colunas obrigatórias ausentes: ${missing.join(", ")}.` };
  }

  const parserErrorsByRow = new Map<number, string[]>();
  const globalParserErrors: string[] = [];

  for (const err of parsed.errors) {
    const detail = `Erro de estrutura CSV (${err.code}): ${err.message}`;
    const hasValidRowIndex =
      typeof err.row === "number" && err.row >= 0 && err.row < parsed.data.length;

    if (hasValidRowIndex && typeof err.row === "number") {
      const list = parserErrorsByRow.get(err.row) ?? [];
      list.push(detail);
      parserErrorsByRow.set(err.row, list);
    } else {
      globalParserErrors.push(detail);
    }
  }

  if (globalParserErrors.length > 0) {
    return { rows: [], fileError: globalParserErrors.join(" | ") };
  }

  const rows: CsvRow[] = parsed.data.map((raw, index) => {
    const line = index + 2;
    const delivery: NewDelivery = {
      sourceLine: line,
      orderCode: (raw.pedido ?? "").trim(),
      customerName: (raw.cliente ?? "").trim(),
      phone: (raw.telefone ?? "").trim(),
      address: (raw.endereco ?? "").trim(),
      windowStart: toTime(raw.janela_inicio ?? ""),
      windowEnd: toTime(raw.janela_fim ?? ""),
      priority: toPriority(raw.prioridade ?? ""),
      notes: (raw.observacoes ?? "").trim(),
    };

    const rowErrors = [
      ...(parserErrorsByRow.get(index) ?? []),
      ...Object.values(validateNewDelivery(delivery)),
    ];

    return { line, delivery, errors: rowErrors };
  });

  // Código repetido dentro do próprio arquivo seria rejeitado pelo backend
  // (issue #49): acusa já na pré-visualização, apontando a primeira linha.
  const firstLineByCode = new Map<string, number>();
  for (const row of rows) {
    const code = row.delivery.orderCode;
    if (code === "") continue;
    const firstLine = firstLineByCode.get(code);
    if (firstLine !== undefined) {
      row.errors.push(`Código de pedido "${code}" repetido no arquivo (linha ${firstLine}).`);
    } else {
      firstLineByCode.set(code, row.line);
    }
  }

  const fileError =
    rows.length === 0
      ? parsed.errors.length > 0
        ? `Erro ao ler o arquivo CSV: ${parsed.errors[0].message}`
        : "O arquivo não tem linhas de dados."
      : null;

  return { rows, fileError };
}