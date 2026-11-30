import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Delivery, RoutePlan } from "@/types/domain";
import type { MockDb } from "./mockDb";
import { mockRoutesService } from "./mockRoutes";

const STORAGE_KEY = "jas-mock-db-v2";

const store = new Map<string, string>();

vi.stubGlobal("localStorage", {
  getItem: (key: string) => store.get(key) ?? null,
  setItem: (key: string, value: string) => void store.set(key, value),
  removeItem: (key: string) => void store.delete(key),
  clear: () => store.clear(),
});

const route: RoutePlan = {
  id: "rota-hoje",
  origin: { name: "Loja", address: "Centro", lat: -12.9714, lng: -38.5014 },
  routes: [
    {
      vehicleId: "v1",
      vehicleName: "Moto 01",
      capacity: 12,
      load: 2,
      stopIds: ["del-1", "del-2"],
      distanceKm: 10,
      durationMin: 40,
      travelMin: 30,
      waitMin: 0,
      serviceMin: 10,
    },
  ],
  totalDistanceKm: 10,
  totalDurationMin: 40,
  status: "planned",
  isSimulation: false,
};

const baseDelivery: Delivery = {
  id: "del-1",
  orderCode: "#1001",
  customerName: "Ana Paula",
  phone: "",
  address: "Rua A, 10",
  lat: -12.97,
  lng: -38.5,
  windowStart: "18:00",
  windowEnd: "20:00",
  hasExplicitTimeWindow: true,
  priority: "normal",
  status: "waiting_departure",
  notes: "",
  issueReason: null,
  completedAt: null,
  history: [{ at: "18:00", text: "Pedido cadastrado" }],
};

function seedDb(deliveries: Delivery[]) {
  const db: MockDb = { deliveries, route };
  store.set(STORAGE_KEY, JSON.stringify(db));
}

describe("mockRoutesService.get — rota encerrada volta ao standby", () => {
  beforeEach(() => {
    store.clear();
  });

  it("retorna a rota enquanto há paradas pendentes de visita", async () => {
    seedDb([
      { ...baseDelivery, id: "del-1", status: "completed" },
      { ...baseDelivery, id: "del-2", orderCode: "#1002", status: "in_progress" },
    ]);

    const plan = await mockRoutesService.get();

    expect(plan).not.toBeNull();
    expect(plan?.routes[0].stopIds).toEqual(["del-1", "del-2"]);
  });

  it("retorna null quando todas as paradas foram encerradas — telas voltam ao standby", async () => {
    seedDb([
      { ...baseDelivery, id: "del-1", status: "completed" },
      { ...baseDelivery, id: "del-2", orderCode: "#1002", status: "issue" },
    ]);

    const plan = await mockRoutesService.get();

    expect(plan).toBeNull();
  });
});
