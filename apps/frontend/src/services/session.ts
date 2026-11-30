const TOKEN_KEY = "jas_auth_token";
const EMAIL_KEY = "jas_auth_email";

// Em testes Node (sem jsdom) não há localStorage — a sessão fica vazia.
const storage: Storage | null =
  typeof localStorage === "undefined" ? null : localStorage;

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((fn) => fn());

/** Lê o token salvo (null quando não há sessão). */
export const getToken = (): string | null => storage?.getItem(TOKEN_KEY) ?? null;
export const getEmail = (): string | null => storage?.getItem(EMAIL_KEY) ?? null;

/** Assina mudanças de sessão — usado pelo useSyncExternalStore no App. */
export function onAuthChange(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function setSession(token: string, email: string): void {
  storage?.setItem(TOKEN_KEY, token);
  storage?.setItem(EMAIL_KEY, email);
  notify();
}

export function clearSession(): void {
  storage?.removeItem(TOKEN_KEY);
  storage?.removeItem(EMAIL_KEY);
  notify();
}
