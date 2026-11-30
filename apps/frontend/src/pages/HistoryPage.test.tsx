import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Delivery } from "@/types/domain";
import { useAppStore } from "@/store/useAppStore";
import HistoryPage from "./HistoryPage";

vi.mock("@/store/useAppStore", () => ({
  useAppStore: vi.fn(),
}));

type MockStoreState = {
  finishedDeliveries: Delivery[];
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

const completedDelivery: Delivery = {
  ...canceledAfterIssue,
  id: "del-11",
  orderCode: "#1011",
  customerName: "Padaria Boa",
  status: "completed",
  previousStatus: null,
  issueReason: null,
  notes: "",
  history: [
    { at: "18:00", text: "Pedido cadastrado" },
    { at: "19:10", text: "Entrega concluída" },
  ],
};

const issueDelivery: Delivery = {
  ...canceledAfterIssue,
  id: "del-12",
  orderCode: "#1012",
  customerName: "Mercado Sol",
  status: "issue",
  previousStatus: "in_progress",
  issueReason: "customer_absent",
  notes: "",
  history: [
    { at: "18:00", text: "Pedido cadastrado" },
    { at: "19:20", text: "Pendência: Cliente ausente" },
  ],
};

describe("HistoryPage — consulta dos desfechos registrados", () => {
  beforeEach(() => {
    currentState = { finishedDeliveries: [] };
    vi.mocked(useAppStore).mockImplementation((selector) =>
      selector(currentState as never),
    );
  });

  it("exibe cancelada após pendência com motivo e rótulo da transição", () => {
    currentState.finishedDeliveries = [canceledAfterIssue];

    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("#1009");
    expect(html).toContain("Marcos Vieira");
    expect(html).toContain("Cliente recusou o pedido");
    expect(html).toContain("Cancelada após pendência");
    expect(html).toContain("Cancelada após pendência registrada");
  });

  it("distingue cancelada antes de sair, sem motivo de pendência", () => {
    currentState.finishedDeliveries = [canceledBeforeDeparture];

    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("Cancelada");
    expect(html).toContain("Entrega cancelada");
    expect(html).not.toContain("após pendência");
  });

  it("lista entregas concluídas e com pendência, não só canceladas", () => {
    currentState.finishedDeliveries = [completedDelivery, issueDelivery];

    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("#1011");
    expect(html).toContain("Padaria Boa");
    expect(html).toContain("Concluída");
    expect(html).toContain("#1012");
    expect(html).toContain("Mercado Sol");
    expect(html).toContain("Pendência");
    expect(html).toContain("Cliente ausente");
  });

  it("mostra estado vazio quando não há entregas encerradas", () => {
    const html = renderToStaticMarkup(<HistoryPage />);

    expect(html).toContain("Nenhuma entrega encerrada");
  });
});
