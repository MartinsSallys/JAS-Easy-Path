import type { Delivery, IssueReason, NewDelivery } from "@/types/domain";
import type {
  BackendEntregaResponseDTO,
  BackendEntregaUpdateDTO,
  BackendGeocodeResponseDTO,
} from "@/types/dto";
import { USE_MOCK } from "./config";
import { HttpError, http } from "./http";
import {
  formatBackendObservacoes,
  parseBackendObservacoes,
  toBackendEntregaCreateDTO,
  toDeliveryFromBackend,
} from "./mappers";
import { isDeliveryEditable } from "@/utils/delivery";
import { mockDeliveriesService } from "./mock/mockDeliveries";
import { formatPedidoConflitos } from "./pedidoConflitos";

const DESFECHOS_ENTREGA = new Set(["ENTREGUE", "FALHA", "CANCELADA"]);

/** O "contrato" que o resto do app usa. Mock e API real cumprem o MESMO contrato. */
export interface DeliveriesService {
  list(): Promise<Delivery[]>;
  /** Entregas com desfecho registrado (ENTREGUE, FALHA, CANCELADA) — consultáveis no histórico. */
  listFinished(): Promise<Delivery[]>;
  create(input: NewDelivery): Promise<Delivery>;
  createMany(inputs: NewDelivery[]): Promise<Delivery[]>;
  update(id: string, input: NewDelivery): Promise<Delivery>;
  remove(id: string): Promise<void>;
  complete(id: string, at: string): Promise<Delivery>;
  reportIssue(id: string, reason: IssueReason, note: string, at: string): Promise<Delivery>;
  resetDemo(): Promise<void>;
}

async function geocodeAddress(address: string): Promise<{ latitude: number; longitude: number }> {
  const geo = await http<BackendGeocodeResponseDTO>("/geocoding/forward", {
    method: "POST",
    body: JSON.stringify({ endereco: address, country_code: "br" }),
  });
  const best = geo.results[0];
  if (!best) {
    throw new HttpError(
      422,
      `Não foi possível localizar coordenadas para o endereço "${address}". Verifique rua, número e cidade.`,
    );
  }
  return { latitude: best.latitude, longitude: best.longitude };
}

function hasConfirmedCoords(
  input: NewDelivery,
): input is NewDelivery & { lat: number; lng: number } {
  return (
    typeof input.lat === "number" &&
    typeof input.lng === "number" &&
    Number.isFinite(input.lat) &&
    Number.isFinite(input.lng)
  );
}

async function resolveCoordinates(
  input: NewDelivery,
): Promise<{ latitude: number; longitude: number }> {
  if (hasConfirmedCoords(input)) {
    return { latitude: input.lat, longitude: input.lng };
  }
  return geocodeAddress(input.address);
}

// Edição do cadastro substitui o recurso inteiro: PUT (api.md seção 3.4).
// No backend real o equivalente é PUT /api/v1/entregas/{id}.

export const httpDeliveriesService: DeliveriesService = {
  async list() {
    const dtos = await http<BackendEntregaResponseDTO[]>("/entregas?limit=500");
    // Entregas CANCELADA não entram nas listas operacionais nem nas rotas do dia
    return dtos.filter((d) => d.status !== "CANCELADA").map(toDeliveryFromBackend);
  },

  async listFinished() {
    const dtos = await http<BackendEntregaResponseDTO[]>("/entregas?limit=500");
    // Todo desfecho registrado vai para o histórico (issue #32): com a rota
    // encerrada fora da operação, entregue, falha e cancelada continuam
    // consultáveis — pendências ainda seguem visíveis na tela de Entregas.
    return dtos
      .filter((d) => DESFECHOS_ENTREGA.has(d.status))
      .map(toDeliveryFromBackend);
  },

async create(input) {
    const coords = await resolveCoordinates(input);
    const payload = toBackendEntregaCreateDTO(input, coords, 1);
    try {
      const created = await http<BackendEntregaResponseDTO>("/entregas", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      return toDeliveryFromBackend(created);
    } catch (err) {
      // O backend responde 409 com a lista de conflitos (issue #49); o 500
      // continua mapeado por segurança para backends ainda sem a correção.
      if (err instanceof HttpError && (err.status === 409 || err.status === 500)) {
        throw new HttpError(
          err.status === 409 ? 409 : 422,
          `Já existe uma entrega cadastrada com o código "${payload.pedido_id}". Nada foi salvo: troque o código e tente de novo.`,
          err.conflitos,
        );
      }
      throw err;
    }
  },

  async createMany(inputs) {
    if (inputs.length === 0) return [];
    const geoList = await http<BackendGeocodeResponseDTO[]>("/geocoding/batch", {
      method: "POST",
      body: JSON.stringify({ enderecos: inputs.map((item) => item.address) }),
    });

    const payloads = inputs.map((input, idx) => {
      const best = geoList[idx]?.results[0];
      if (!best) {
        const lineNumber = input.sourceLine ?? idx + 2;
        throw new HttpError(
          422,
          `Endereço não encontrado na linha ${lineNumber}: "${input.address}".`,
        );
      }
      return toBackendEntregaCreateDTO(
        input,
        { latitude: best.latitude, longitude: best.longitude },
        idx + 1,
      );
    });

    try {
      const createdList = await http<BackendEntregaResponseDTO[]>("/entregas/batch", {
        method: "POST",
        body: JSON.stringify({ entregas: payloads }),
      });
      return createdList.map(toDeliveryFromBackend);
    } catch (err) {
      // 409 traz detail.conflitos com o índice de cada pedido repetido —
      // a mensagem aponta os códigos e as linhas do CSV (issue #49).
      if (err instanceof HttpError && err.status === 409 && err.conflitos?.length) {
        throw new HttpError(409, formatPedidoConflitos(err.conflitos, inputs), err.conflitos);
      }
      throw err;
    }
  },

  async update(id, input) {
    const current = await http<BackendEntregaResponseDTO>(`/entregas/${id}`);
    const existing = toDeliveryFromBackend(current);
    if (!isDeliveryEditable(existing)) {
      throw new HttpError(
        409,
        current.rota_id !== null
          ? "Entrega já vinculada a uma rota — alterar o cadastro não recalcula a sequência otimizada."
          : "Só é possível editar entregas aguardando saída.",
      );
    }

    // Usa as coordenadas confirmadas na sugestão quando disponíveis; caso contrário,
    // re-geocodifica só se o endereço textual tiver mudado.
    const coords = hasConfirmedCoords(input)
      ? { latitude: input.lat, longitude: input.lng }
      : input.address.trim() === current.endereco.trim()
        ? { latitude: current.latitude, longitude: current.longitude }
        : await geocodeAddress(input.address);

    const startRaw = input.windowStart.trim();
    const endRaw = input.windowEnd.trim();
    if ((startRaw === "") !== (endRaw === "")) {
      throw new Error("Informe o início e o fim da janela, ou deixe os dois em branco.");
    }

    // Corrigir a pendência "endereço não localizado" devolve a entrega à fila.
    const fixingAddressIssue =
      existing.status === "issue" && existing.issueReason === "address_not_found";

    const body: BackendEntregaUpdateDTO = {
      pedido_id: input.orderCode.trim() || current.pedido_id,
      endereco: input.address.trim(),
      latitude: coords.latitude,
      longitude: coords.longitude,
      demanda: current.demanda,
      // Janela vazia volta a herdar o expediente (api.md 3.4).
      janela_inicio: startRaw === "" ? null : startRaw,
      janela_fim: endRaw === "" ? null : endRaw,
      observacoes: formatBackendObservacoes({
        customerName: input.customerName,
        phone: input.phone,
        priority: input.priority,
        notes: input.notes,
      }),
      status: fixingAddressIssue ? "PENDENTE" : undefined,
    };

    const updated = await http<BackendEntregaResponseDTO>(`/entregas/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
    return toDeliveryFromBackend(updated);
  },

  async remove(id) {
    await http<void>(`/entregas/${id}`, { method: "DELETE" });
  },

  async complete(id, _at) {
    const current = await http<BackendEntregaResponseDTO>(`/entregas/${id}`);
    const parsed = parseBackendObservacoes(current.observacoes, `Pedido ${current.pedido_id}`);
    const body: BackendEntregaUpdateDTO = {
      status: "ENTREGUE",
      observacoes: formatBackendObservacoes({
        customerName: parsed.customerName,
        phone: parsed.phone,
        priority: parsed.priority,
        notes: parsed.notes,
      }),
    };
    const updated = await http<BackendEntregaResponseDTO>(`/entregas/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
    return toDeliveryFromBackend(updated);
  },

  async reportIssue(id, reason, note, _at) {
    const current = await http<BackendEntregaResponseDTO>(`/entregas/${id}`);
    const parsed = parseBackendObservacoes(current.observacoes, `Pedido ${current.pedido_id}`);
    const mergedNotes = [parsed.notes, note.trim()].filter(Boolean).join(" — ");
    const body: BackendEntregaUpdateDTO = {
      status: "FALHA",
      observacoes: formatBackendObservacoes({
        customerName: parsed.customerName,
        phone: parsed.phone,
        priority: parsed.priority,
        issueReason: reason,
        notes: mergedNotes,
      }),
    };
    const updated = await http<BackendEntregaResponseDTO>(`/entregas/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
    return toDeliveryFromBackend(updated);
  },

  async resetDemo() {},
};

export const deliveriesService: DeliveriesService = USE_MOCK
  ? mockDeliveriesService
  : httpDeliveriesService;