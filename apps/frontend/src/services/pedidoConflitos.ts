import type { NewDelivery } from "@/types/domain";
import type { BackendConflitoPedidoDTO } from "@/types/dto";

function joinPt(items: string[]): string {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} e ${items[items.length - 1]}`;
}

function describeConflito(c: BackendConflitoPedidoDTO, inputs: NewDelivery[]): string {
  const linha = inputs[c.indice]?.sourceLine ?? c.indice + 2;
  return `${c.pedido_id} (linha ${linha})`;
}

/**
 * Monta a mensagem do 409 de /entregas e /entregas/batch (issue #49) com os
 * códigos e as linhas do CSV. Usada pelo serviço HTTP e pelo mock, para a demo
 * mostrar o mesmo texto da API real.
 */
export function formatPedidoConflitos(
  conflitos: BackendConflitoPedidoDTO[],
  inputs: NewDelivery[],
): string {
  const cadastrados = conflitos.filter((c) => c.motivo === "ja_cadastrado");
  const repetidos = conflitos.filter((c) => c.motivo !== "ja_cadastrado");

  const partes: string[] = [];
  if (cadastrados.length === 1) {
    partes.push(
      `O pedido ${describeConflito(cadastrados[0], inputs)} já está cadastrado`,
    );
  } else if (cadastrados.length > 1) {
    partes.push(
      `Os pedidos ${joinPt(cadastrados.map((c) => describeConflito(c, inputs)))} já estão cadastrados`,
    );
  }
  if (repetidos.length === 1) {
    partes.push(
      `o pedido ${describeConflito(repetidos[0], inputs)} está repetido no arquivo`,
    );
  } else if (repetidos.length > 1) {
    partes.push(
      `os pedidos ${joinPt(repetidos.map((c) => describeConflito(c, inputs)))} estão repetidos no arquivo`,
    );
  }

  const detalhe = partes.join("; ");
  return `${detalhe}. Nenhuma entrega foi importada: troque os códigos e importe de novo.`;
}
