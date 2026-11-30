import { afterEach, describe, expect, it, vi } from "vitest";

async function loadConfig(env: {
  VITE_API_URL?: string;
  VITE_USE_MOCK?: string;
}) {
  vi.resetModules();
  vi.stubEnv("VITE_API_URL", env.VITE_API_URL);
  vi.stubEnv("VITE_USE_MOCK", env.VITE_USE_MOCK);
  return import("./config");
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("config", () => {
  it("usa mock por padrão, sem .env", async () => {
    const config = await loadConfig({
      VITE_API_URL: undefined,
      VITE_USE_MOCK: undefined,
    });
    expect(config.USE_MOCK).toBe(true);
    expect(config.API_URL).toBe("http://localhost:8000/api/v1");
  });

  it("VITE_USE_MOCK=false desliga o mock", async () => {
    const config = await loadConfig({ VITE_USE_MOCK: "false" });
    expect(config.USE_MOCK).toBe(false);
  });

  it("remove barra final de VITE_API_URL (evita //entregas)", async () => {
    const config = await loadConfig({
      VITE_API_URL: "https://jas-easy-path-api.onrender.com/api/v1/",
    });
    expect(config.API_URL).toBe("https://jas-easy-path-api.onrender.com/api/v1");
  });
});
