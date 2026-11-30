import type { Delivery, NewDelivery, Place, RoutePlan } from "@/types/domain";
import type { BackendConflitoPedidoDTO } from "@/types/dto";
import { isDeliveryEditable } from "@/utils/delivery";
import { issueLabel } from "@/utils/format";
import { currentHHmm } from "@/utils/time";
import type { DeliveriesService } from "../deliveriesService";
import { HttpError } from "../http";
import { formatPedidoConflitos } from "../pedidoConflitos";
import { fakeGeocode } from "./fakeGeocode";
import { loadDb, recalcRoute, resetDb, saveDb, wait, type MockDb } from "./mockDb";

function resolveMockCoords(input: NewDelivery, origin: Place) {
  if (
    typeof input.lat === "number" &&
    typeof input.lng === "number" &&
    Number.isFinite(input.lat) &&
    Number.isFinite(input.lng)
  ) {
    return { lat: input.lat, lng: input.lng };
  }
  return fakeGeocode(input.address, origin);
}

function build(input: NewDelivery, db: MockDb, position: number): Delivery {
  const { lat: _ignoredLat, lng: _ignoredLng, ...rest } = input;
  return {
    id: crypto.randomUUID(),
    ...rest,
    orderCode: input.orderCode || `#${1001 + db.deliveries.length + position}`,
    hasExplicitTimeWindow: input.windowStart.trim() !== "" || input.windowEnd.trim() !== "",
    ...resolveMockCoords(input, db.route.origin),
    status: "waiting_departure",
    issueReason: null,
    completedAt: null,
    history: [{ at: currentHHmm(), text: "Pedido cadastrado" }],
  };
}

function removeStopFromVehicles(route: RoutePlan, targetId: string): RoutePlan {
  return {
    ...route,
    routes: route.routes.map((r) => ({
      ...r,
      stopIds: r.stopIds.filter((stopId) => stopId !== targetId),
    })),
  };
}

/** No mock o vínculo com rota (`routeId`) é derivado das paradas do plano do dia. */
function routeIdOf(deliveryId: string, db: MockDb): string | null {
  const linked = db.route.routes.some((r) => r.stopIds.includes(deliveryId));
  return linked ? db.route.id : null;
}

function change(id: string, update: (d: Delivery, db: MockDb) => Delivery): Delivery {
  const db = loadDb();
  const current = db.deliveries.find((d) => d.id === id);
  if (!current) throw new Error("Entrega não encontrada.");
  const updated = update(current, db);
  saveDb({ ...db, deliveries: db.deliveries.map((d) => (d.id === id ? updated : d)) });
  return updated;
}

export const mockDeliveriesService: DeliveriesService = {
  async list() {
    await wait();
    const db = loadDb();
    // Entregas canceladas ficam fora das listas operacionais, como na API real.
    return db.deliveries
      .filter((d) => d.status !== "canceled")
      .map((d) => ({ ...d, routeId: routeIdOf(d.id, db) }));
  },

  async listFinished() {
    await wait();
    const db = loadDb();
    // Mesma regra da API real: todo desfecho (concluída, pendência ou
    // cancelada) é consultável no histórico.
    return db.deliveries
      .filter((d) => ["completed", "issue", "canceled"].includes(d.status))
      .map((d) => ({ ...d, routeId: routeIdOf(d.id, db) }));
  },

  async create(input) {
    await wait();
    const db = loadDb();
    const created = build(input, db, 0);
    // Mesma regra do backend (issue #49): código já cadastrado — inclusive de
    // entrega cancelada — vira 409, não grava nada.
    if (db.deliveries.some((d) => d.orderCode === created.orderCode)) {
      throw new HttpError(
        409,
        `Já existe uma entrega cadastrada com o código "${created.orderCode}". Nada foi salvo: troque o código e tente de novo.`,
        [{ indice: 0, pedido_id: created.orderCode, motivo: "ja_cadastrado" }],
      );
    }
    saveDb({
      ...db,
      deliveries: [...db.deliveries, created],
    });
    return created;
  },

  async createMany(inputs) {
    await wait();
    const db = loadDb();
    const existentes = new Set(db.deliveries.map((d) => d.orderCode));
    const vistos = new Set<string>();
    const conflitos: BackendConflitoPedidoDTO[] = [];
    inputs.forEach((input, indice) => {
      const code = input.orderCode.trim();
      if (!code) return; // código vazio recebe fallback gerado, nunca conflita
      if (existentes.has(code)) {
        conflitos.push({ indice, pedido_id: code, motivo: "ja_cadastrado" });
      } else if (vistos.has(code)) {
        conflitos.push({ indice, pedido_id: code, motivo: "repetido_no_lote" });
      } else {
        vistos.add(code);
      }
    });
    // Lote atômico como na API real: qualquer conflito rejeita tudo.
    if (conflitos.length > 0) {
      throw new HttpError(409, formatPedidoConflitos(conflitos, inputs), conflitos);
    }
    const created = inputs.map((input, index) => build(input, db, index));
    saveDb({
      ...db,
      deliveries: [...db.deliveries, ...created],
    });
    return created;
  },

  async update(id, input) {
    await wait();
    const origin = loadDb().route.origin;
    const updated = change(id, (d, db) => {
      if (!isDeliveryEditable({ ...d, routeId: routeIdOf(d.id, db) })) {
        throw new Error(
          "Só é possível editar entregas aguardando — a rota já otimizada não é recalculada.",
        );
      }
      const fixingAddressIssue =
        d.status === "issue" && d.issueReason === "address_not_found";
      const { lat: _ignoredLat, lng: _ignoredLng, ...rest } = input;
      const nextCoords =
        typeof input.lat === "number" &&
        typeof input.lng === "number" &&
        Number.isFinite(input.lat) &&
        Number.isFinite(input.lng)
          ? { lat: input.lat, lng: input.lng }
          : input.address !== d.address
            ? fakeGeocode(input.address, origin)
            : {};
      return {
        ...d,
        ...rest,
        orderCode: input.orderCode || d.orderCode,
        hasExplicitTimeWindow:
          input.windowStart.trim() !== "" || input.windowEnd.trim() !== "",
        ...nextCoords,
        status: fixingAddressIssue ? "waiting_departure" : d.status,
        issueReason: fixingAddressIssue ? null : d.issueReason,
        history: [...d.history, { at: currentHHmm(), text: "Pedido editado" }],
      };
    });
    saveDb(recalcRoute(loadDb()));
    return updated;
  },

  async remove(id) {
    await wait();
    const db = loadDb();
    const target = db.deliveries.find((d) => d.id === id);
    // Mesma regra do DELETE /entregas/{id} (issue #32): só estados
    // operacionais em curso são bloqueados. Entrega com pendência pode
    // ser cancelada — vira "canceled" preservando o motivo e o status
    // anterior, e continua consultável no histórico, como na API real.
    if (target?.status === "in_progress" || target?.status === "completed") {
      throw new Error(
        "Entrega em andamento ou concluída não pode ser excluída — faz parte do histórico da rota.",
      );
    }
    saveDb(
      recalcRoute({
        deliveries: db.deliveries.map((d) =>
          d.id === id
            ? {
                ...d,
                previousStatus: d.status,
                status: "canceled",
                history: [
                  ...d.history,
                  {
                    at: currentHHmm(),
                    text:
                      d.status === "issue"
                        ? "Cancelada após pendência registrada"
                        : "Entrega cancelada",
                  },
                ],
              }
            : d,
        ),
        route: removeStopFromVehicles(db.route, id),
      }),
    );
  },

  async complete(id, at) {
    await wait();
    return change(id, (d) => ({
      ...d,
      status: "completed",
      completedAt: at,
      issueReason: null,
      history: [...d.history, { at, text: "Entrega concluída" }],
    }));
  },

  async reportIssue(id, reason, note, at) {
    await wait();
    return change(id, (d) => ({
      ...d,
      status: "issue",
      issueReason: reason,
      notes: note || d.notes,
      history: [...d.history, { at, text: `Pendência: ${issueLabel[reason]}` }],
    }));
  },

  async resetDemo() {
    await wait();
    resetDb();
  },
};