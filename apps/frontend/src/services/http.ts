import type { ApiErrorDTO, BackendConflitoPedidoDTO } from "@/types/dto";
import { API_URL } from "./config";
import { clearSession, getToken } from "./session";

export class HttpError extends Error {
  readonly status: number;
  /** Lista de pedidos em conflito devolvida no 409 de /entregas (issue #49). */
  readonly conflitos?: BackendConflitoPedidoDTO[];

  constructor(status: number, message: string, conflitos?: BackendConflitoPedidoDTO[]) {
    super(message);
    this.name = "HttpError";
    this.status = status;
    this.conflitos = conflitos;
  }
}

interface FastApiValidationItem {
  loc?: (string | number)[];
  msg?: string;
}

interface FastApiDetailObject {
  message?: string;
  conflitos?: BackendConflitoPedidoDTO[];
}

interface FastApiErrorBody extends Partial<ApiErrorDTO> {
  detail?: string | FastApiValidationItem[] | FastApiDetailObject;
}

function extractErrorMessage(body: FastApiErrorBody, fallback: string): string {
  if (body.error?.message) {
    return body.error.message;
  }
  if (typeof body.detail === "string" && body.detail.trim() !== "") {
    return body.detail;
  }
  if (Array.isArray(body.detail) && body.detail.length > 0) {
    return body.detail
      .map((item) => {
        const field = item.loc ? item.loc.slice(1).join(".") : "";
        return field ? `${field}: ${item.msg ?? "valor inválido"}` : (item.msg ?? "valor inválido");
      })
      .join(" | ");
  }
  if (
    body.detail &&
    typeof body.detail === "object" &&
    !Array.isArray(body.detail) &&
    body.detail.message
  ) {
    return body.detail.message;
  }
  return fallback;
}

function extractConflitos(body: FastApiErrorBody): BackendConflitoPedidoDTO[] | undefined {
  if (body.detail && typeof body.detail === "object" && !Array.isArray(body.detail)) {
    return Array.isArray(body.detail.conflitos) ? body.detail.conflitos : undefined;
  }
  return undefined;
}

/** Único lugar do projeto que chama fetch. Devolve o JSON já tipado como T. */
export async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...init,
  });

  if (response.status === 401 && token) {
    // Sessão expirada/revogada no servidor: volta para a tela de login.
    clearSession();
  }

  if (!response.ok) {
    let message = `Erro ${response.status} ao chamar ${path}`;
    let conflitos: BackendConflitoPedidoDTO[] | undefined;
    try {
      const body = (await response.json()) as FastApiErrorBody;
      message = extractErrorMessage(body, message);
      conflitos = extractConflitos(body);
    } catch {
      // mantém a mensagem padrão se a resposta não vier em JSON
    }
    throw new HttpError(response.status, message, conflitos);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}