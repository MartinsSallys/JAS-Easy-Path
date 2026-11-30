import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Delivery } from "@/types/domain";

// zustand usa o server snapshot (estado inicial) em renderToStaticMarkup, então
// a store é mockada direto para controlar as entregas exibidas.
const mockState = vi.hoisted(() => ({
  deliveries: [] as Delivery[],
  finishedDeliveries: [] as Delivery[],
  loading: false,
  error: null as string | null,
  initialized: true,
  route: null,
  nowSimulated: "10:00",
  addDelivery: vi.fn(),
  importDeliveries: vi.fn(),
  updateDelivery: vi.fn(),
  removeDelivery: vi.fn(),
  refresh: vi.fn(),
  setNowSimulated: vi.fn(),
  resetDemo: vi.fn(),
}));

vi.mock("@/store/useAppStore", () => ({
  useAppStore: (selector: (s: typeof mockState) => unknown) => selector(mockState),
}));

import DeliveriesPage from "./DeliveriesPage";

const makeDelivery = (id: string, orderCode: string, status: Delivery["status"]): Delivery => ({
  id,
  orderCode,
  customerName: "Cliente Teste",
  phone: "",
  address: "Rua Teste, 1",
  lat: -5.09,
  lng: -42.8,
  windowStart: "08:00",
  windowEnd: "18:00",
  priority: "normal",
  status,
  notes: "",
  issueReason: null,
  completedAt: status === "completed" ? "17:00" : null,
  history: [],
});

describe("DeliveriesPage — concluídas saem do painel", () => {
  beforeEach(() => {
    mockState.deliveries = [
      makeDelivery("d1", "#2001", "waiting_departure"),
      makeDelivery("d2", "#2002", "completed"),
      makeDelivery("d3", "#2003", "issue"),
    ];
  });

  it("não renderiza entregas concluídas nem o filtro Concluídas", () => {
    const html = renderToStaticMarkup(<DeliveriesPage />);
    expect(html).toContain("#2001");
    expect(html).not.toContain("#2002");
    expect(html).toContain("#2003");
    expect(html).not.toContain("Concluídas");
    expect(html).toContain("2 pedido(s) cadastrado(s) hoje");
  });
});
