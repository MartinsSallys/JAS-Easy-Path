import { http } from "./http";
import { clearSession, setSession } from "./session";

interface SessaoResponse {
  token: string;
  expira_em: string;
  email: string;
}

/** Passo 1 do login: pede à API que envie o código de 6 dígitos. */
export function solicitarCodigo(email: string): Promise<void> {
  return http<void>("/auth/codigo", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

/** Passo 2: troca e-mail + código por um token de sessão. */
export async function verificarCodigo(email: string, codigo: string): Promise<void> {
  const sessao = await http<SessaoResponse>("/auth/sessoes", {
    method: "POST",
    body: JSON.stringify({ email, codigo }),
  });
  setSession(sessao.token, sessao.email);
}

/** Encerra a sessão na API e limpa o token local. */
export async function logout(): Promise<void> {
  try {
    await http<void>("/auth/sessoes/atual", { method: "DELETE" });
  } finally {
    clearSession();
  }
}
