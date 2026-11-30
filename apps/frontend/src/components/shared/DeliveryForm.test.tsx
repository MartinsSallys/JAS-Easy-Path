import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { NewDelivery } from "@/types/domain";
import { formatBrPhone, isValidOptionalPhone } from "@/utils/validation";

const configState = vi.hoisted(() => ({
  USE_MOCK: false,
  API_URL: "http://test.local",
}));

vi.mock("@/services/config", () => configState);

const hookHarness = vi.hoisted(() => ({
  slot: 0,
  states: [] as unknown[],
  effects: [] as Array<() => void | (() => void)>,
  reset() {
    this.slot = 0;
    this.states = [];
    this.effects = [];
  },
  beginRender() {
    this.slot = 0;
    this.effects = [];
  },
  flushEffects() {
    for (const effect of this.effects) {
      effect();
    }
  },
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();
  return {
    ...actual,
    useState<T>(initial: T | (() => T)) {
      const idx = hookHarness.slot++;
      if (!(idx in hookHarness.states)) {
        hookHarness.states[idx] =
          typeof initial === "function" ? (initial as () => T)() : initial;
      }
      const setState = (next: T | ((prev: T) => T)) => {
        hookHarness.states[idx] =
          typeof next === "function"
            ? (next as (prev: T) => T)(hookHarness.states[idx] as T)
            : next;
      };
      return [hookHarness.states[idx] as T, setState] as const;
    },
    useRef<T>(initial: T) {
      const idx = hookHarness.slot++;
      if (!(idx in hookHarness.states)) {
        hookHarness.states[idx] = { current: initial };
      }
      return hookHarness.states[idx] as { current: T };
    },
    useEffect(effect: () => void | (() => void)) {
      hookHarness.effects.push(effect);
    },
  };
});

import { searchAddressSuggestions } from "@/services/addressSuggestions";
import { httpDeliveriesService } from "@/services/deliveriesService";
import { DeliveryForm } from "./DeliveryForm";

interface RenderedSnapshot {
  text: string;
  addressChange?: (event: { target: { value: string } }) => void;
  customerChange?: (event: { target: { value: string } }) => void;
  phoneChange?: (event: { target: { value: string } }) => void;
  suggestionSelect?: (event: { preventDefault: () => void }) => void;
  formSubmit?: (event: { preventDefault: () => void }) => Promise<void>;
  hasListbox: boolean;
}

function inspectTree(node: unknown, snap: RenderedSnapshot): void {
  if (node === null || node === undefined || typeof node === "boolean") return;
  if (typeof node === "string" || typeof node === "number") {
    snap.text += String(node);
    return;
  }
  if (Array.isArray(node)) {
    for (const child of node) inspectTree(child, snap);
    return;
  }
  if (typeof node === "object" && "type" in node && "props" in node) {
    const el = node as { type: unknown; props: Record<string, unknown> };
    if (typeof el.type === "function") {
      inspectTree((el.type as (p: Record<string, unknown>) => unknown)(el.props), snap);
      return;
    }
    if (el.type === "form" && typeof el.props.onSubmit === "function") {
      snap.formSubmit = el.props.onSubmit as RenderedSnapshot["formSubmit"];
    }
    if (el.type === "ul" && el.props.role === "listbox") {
      snap.hasListbox = true;
    }
    if (el.type === "input") {
      if (el.props.id === "customerName" && typeof el.props.onChange === "function") {
        snap.customerChange = el.props.onChange as RenderedSnapshot["customerChange"];
      }
      if (el.props.id === "phone" && typeof el.props.onChange === "function") {
        snap.phoneChange = el.props.onChange as RenderedSnapshot["phoneChange"];
      }
      if (el.props.id === "address" && typeof el.props.onChange === "function") {
        snap.addressChange = el.props.onChange as RenderedSnapshot["addressChange"];
      }
    }
    if (
      el.type === "li" &&
      el.props.role === "option" &&
      typeof el.props.onMouseDown === "function" &&
      !snap.suggestionSelect
    ) {
      snap.suggestionSelect = el.props.onMouseDown as RenderedSnapshot["suggestionSelect"];
    }
    inspectTree(el.props.children, snap);
  }
}

function renderFormTree(onSubmit: (values: NewDelivery) => Promise<void>): RenderedSnapshot {
  hookHarness.beginRender();
  const tree = DeliveryForm({ onSubmit, onCancel: () => {} });
  const snap: RenderedSnapshot = { text: "", hasListbox: false };
  inspectTree(tree, snap);
  return snap;
}

describe("DeliveryForm — sugestão de endereço, coordenadas no salvamento e validações", () => {
beforeEach(() => {
    configState.USE_MOCK = false;
    hookHarness.reset();
    vi.stubGlobal("window", globalThis);
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("seleciona sugestão de endereço, envia lat/lng confirmados e evita segunda geocodificação ao salvar", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/geocoding/forward")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ambiguous: false,
              results: [
                {
                  display_name: "Avenida Frei Serafim, Centro, Teresina - PI",
                  latitude: -5.08755,
                  longitude: -42.80491,
                  confidence: 0.92,
                  address_components: {},
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/entregas")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 42,
              pedido_id: "#3001",
              endereco: "Avenida Frei Serafim, Centro, Teresina - PI",
              latitude: -5.08755,
              longitude: -42.80491,
              demanda: 1,
              janela_inicio: "08:00",
              janela_fim: "18:00",
              status: "PENDENTE",
              rota_id: null,
              observacoes: null,
              created_at: "2026-11-29T10:00:00Z",
              updated_at: "2026-11-29T10:00:00Z",
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.reject(new Error(`URL inesperada: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    const submitHandler = async (values: NewDelivery) => {
      await httpDeliveriesService.create(values);
    };

    const initial = renderFormTree(submitHandler);
    initial.customerChange?.({ target: { value: "Maria Clara" } });
    initial.phoneChange?.({ target: { value: "86999887766" } });
    initial.addressChange?.({ target: { value: "Frei Serafim" } });

    renderFormTree(submitHandler);
    hookHarness.flushEffects();
    await vi.advanceTimersByTimeAsync(500);

    const withSuggestions = renderFormTree(submitHandler);
    expect(withSuggestions.hasListbox).toBe(true);
    expect(withSuggestions.text).toContain("Avenida Frei Serafim, Centro, Teresina - PI");
    expect(withSuggestions.suggestionSelect).toBeDefined();
    withSuggestions.suggestionSelect?.({ preventDefault: () => {} });

    const confirmed = renderFormTree(submitHandler);
    expect(confirmed.text).toContain("Endereço e coordenadas confirmados (-5.08755, -42.80491)");
    await confirmed.formSubmit?.({ preventDefault: () => {} });

    const urls = fetchMock.mock.calls.map(([u]) => String(u));
    expect(urls.filter((u) => u.endsWith("/geocoding/forward"))).toHaveLength(1);
    expect(urls.filter((u) => u.endsWith("/entregas"))).toHaveLength(1);

    const entregaCall = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/entregas"));
    const body = JSON.parse(String(entregaCall?.[1]?.body));
    expect(body.latitude).toBe(-5.08755);
    expect(body.longitude).toBe(-42.80491);
    expect(body.endereco).toBe("Avenida Frei Serafim, Centro, Teresina - PI");
  });

  it("exibe aviso quando a busca de endereço não retorna resultados", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ ambiguous: false, results: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    const noopSubmit = async () => {};
    const initial = renderFormTree(noopSubmit);
    initial.addressChange?.({ target: { value: "Rua Inexistente XYZ 999" } });

    renderFormTree(noopSubmit);
    hookHarness.flushEffects();
    await vi.advanceTimersByTimeAsync(500);

    const empty = renderFormTree(noopSubmit);
    expect(empty.text).toContain("Nenhuma sugestão encontrada para este trecho");
    expect(empty.hasListbox).toBe(false);
  });

  it("formata e valida telefones brasileiros e filtra sugestões no modo demo", async () => {
    configState.USE_MOCK = true;
    expect(formatBrPhone("86999887766")).toBe("(86) 99988-7766");
    expect(formatBrPhone("8632221100")).toBe("(86) 3222-1100");
    expect(isValidOptionalPhone("(86) 99988-7766")).toBe(true);
    expect(isValidOptionalPhone("(86) 3222-1100")).toBe(true);
    expect(isValidOptionalPhone("(86) 9998")).toBe(false);

    const demoMatches = await searchAddressSuggestions("Pituba");
    expect(demoMatches.length).toBeGreaterThan(0);
    expect(demoMatches[0].label).toContain("Pituba");
  });
});