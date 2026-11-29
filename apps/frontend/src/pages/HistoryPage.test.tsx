import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Delivery } from "@/types/domain";
import { useAppStore } from "@/store/useAppStore";
import HistoryPage from "./HistoryPage";

vi.mock("@/store/useAppStore", () => ({
  useAppStore: vi.fn(),
}));

type MockStoreState = {
  canceledDeliveries: Delivery[];
};

let currentState: MockStoreState;

const canceledAfterIssue: Delivery = {
  id: "del-9",
  orderCode: "#1009",
  customerName: "Marcos Vieira",
  phone: "71988887777",
  address: "Rua C, 88 - Centro",
  lat: -12.975,
  lng: -38.505,
  windowStart: "19:00",
  windowEnd: "20:00",
  hasExplicitTimeWindow: true,
  priority: "normal",
  status: "canceled",
  previousStatus: "issue",
  notes: "Cliente recusou o pedido",
  issueReason: "customer_refused",
  completedAt: null,
  history: [
    { at: "18:00", text: "Pedido cadastrado" },
    { at: "19:30", text: "Pendência: Cliente recusou o pedido" },
    { at: "20:05", text: "Cancelada após pendência registrada" },
  ],
};

const canceledBeforeDeparture: Delivery = {
  ...canceledAfterIssue,
  id: "del-10",
  orderCode: "#1010",
  customerName: "Loja Teste",
  previousStatus: "waiting_departure",
  issueReason: null,
  notes: "",
  history: [
    { at: "18:00", text: "Pedido cadastrado" },
    { at: "18:40", text: "Entrega cancelada" },
  ],
};

describe("HistoryPage — consulta de entregas canceladas (issue #32)", () => {
  beforeEach(() => {
    currentState = { canceledDeliveries: [] };
    vi.mocked(useAppStore).mockImplementation((selector) =>
      selector(currentState as never),
    );
  });

  it("exibe cancelada após pendência com motivo e rótulo da transição", () => {
    currentState.canceledDeliveries = [canceledAfterIssue];

    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("#1009");
    expect(html).toContain("Marcos Vieira");
    expect(html).toContain("Cliente recusou o pedido");
    expect(html).toContain("Após pendência");
    expect(html).toContain("Cancelada após pendência registrada");
  });

  it("distingue cancelada antes de sair, sem motivo de pendência", () => {
    currentState.canceledDeliveries = [canceledBeforeDeparture];

    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("Antes de sair");
    expect(html).toContain("Entrega cancelada");
    expect(html).not.toContain("Após pendência");
  });

  it("mostra estado vazio quando não há canceladas", () => {
    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("Nenhuma entrega cancelada");
  });
});
