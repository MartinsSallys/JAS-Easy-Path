import { useState } from "react";
import { Loader2, Mail } from "lucide-react";
import { solicitarCodigo, verificarCodigo } from "@/services/auth";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Field } from "@/components/ui/Field";
import { inputClass } from "@/components/ui/fieldStyles";

type Etapa = "email" | "codigo";

/** Login sem senha: e-mail → código de 6 dígitos enviado pela API. */
export default function LoginPage() {
  const [etapa, setEtapa] = useState<Etapa>("email");
  const [email, setEmail] = useState("");
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const pedirCodigo = async () => {
    setErro(null);
    setEnviando(true);
    try {
      await solicitarCodigo(email);
      setEtapa("codigo");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível enviar o código.");
    } finally {
      setEnviando(false);
    }
  };

  const entrar = async () => {
    setErro(null);
    setEnviando(true);
    try {
      await verificarCodigo(email, codigo);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Código inválido ou expirado.");
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <Card className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-blue-100">
            <Mail className="h-6 w-6 text-blue-600" aria-hidden="true" />
          </div>
          <h1 className="text-xl font-semibold text-slate-900">JAS Easy Path</h1>
          <p className="mt-1 text-sm text-slate-600">
            {etapa === "email"
              ? "Informe seu e-mail para receber o código de acesso."
              : `Enviamos um código de 6 dígitos para ${email}.`}
          </p>
        </div>

        {etapa === "email" ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void pedirCodigo();
            }}
            className="space-y-4"
          >
            <Field id="login-email" label="E-mail" error={erro ?? undefined} required>
              <input
                id="login-email"
                type="email"
                required
                autoFocus
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="voce@empresa.com"
                className={inputClass(Boolean(erro))}
              />
            </Field>
            <Button type="submit" className="w-full" disabled={enviando}>
              {enviando ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              Enviar código
            </Button>
          </form>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void entrar();
            }}
            className="space-y-4"
          >
            <Field id="login-codigo" label="Código de acesso" error={erro ?? undefined} required>
              <input
                id="login-codigo"
                type="text"
                required
                autoFocus
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                pattern="\d{6}"
                value={codigo}
                onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ""))}
                placeholder="000000"
                className={`${inputClass(Boolean(erro))} text-center text-lg tracking-[0.5em]`}
              />
            </Field>
            <Button type="submit" className="w-full" disabled={enviando || codigo.length !== 6}>
              {enviando ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              Entrar
            </Button>
            <div className="flex justify-between text-sm">
              <button
                type="button"
                className="text-slate-600 underline-offset-2 hover:underline"
                onClick={() => {
                  setEtapa("email");
                  setCodigo("");
                  setErro(null);
                }}
              >
                Trocar e-mail
              </button>
              <button
                type="button"
                className="text-blue-600 underline-offset-2 hover:underline disabled:opacity-50"
                disabled={enviando}
                onClick={() => void pedirCodigo()}
              >
                Reenviar código
              </button>
            </div>
          </form>
        )}
      </Card>
    </div>
  );
}
