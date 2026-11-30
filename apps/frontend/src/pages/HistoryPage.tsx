import { useState } from "react";
import { Search } from "lucide-react";
import type { Delivery } from "@/types/domain";
import { useAppStore } from "@/store/useAppStore";
import { issueLabel } from "@/utils/format";
import { Badge } from "@/components/ui/Badge";
import type { Tone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";

/**
 * Consulta dos desfechos registrados (issue #32): entregas concluídas,
 * com pendência ou canceladas saem da operação — e a rota encerrada some
 * das telas — mas continuam visíveis aqui, inclusive o motivo da
 * pendência e se o cancelamento veio após uma ocorrência.
 */
export default function HistoryPage() {
  const finished = useAppStore((s) => s.finishedDeliveries);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Delivery | null>(null);

  const visible = finished.filter((d) => {
    const text = `${d.orderCode} ${d.customerName} ${d.address}`.toLowerCase();
    return text.includes(search.trim().toLowerCase());
  });

  const afterIssue = (d: Delivery) => d.previousStatus === "issue";

  const desfecho = (d: Delivery): { label: string; tone: Tone } => {
    if (d.status === "completed") return { label: "Concluída", tone: "green" };
    if (d.status === "issue") return { label: "Pendência", tone: "orange" };
    return afterIssue(d)
      ? { label: "Cancelada após pendência", tone: "gray" }
      : { label: "Cancelada", tone: "gray" };
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Histórico</h1>
        <p className="text-sm text-slate-500">
          {finished.length} entrega(s) com desfecho registrado — conservadas para consulta
        </p>
      </div>

      <Card className="space-y-4">
        <div className="relative w-full md:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            placeholder="Buscar cliente, pedido ou endereço..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="min-h-10 w-full rounded-lg border border-slate-300 bg-white pr-3 pl-9 text-sm"
          />
        </div>

        {visible.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center">
            <p className="text-sm font-medium text-slate-700">Nenhuma entrega encerrada</p>
            <p className="mt-1 text-xs text-slate-500">
              Entregas concluídas, com pendência ou canceladas aparecem aqui com o desfecho preservado.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs text-slate-500 uppercase">
                <tr>
                  <th className="py-3 pr-3">Pedido</th>
                  <th className="px-3 py-3">Cliente</th>
                  <th className="px-3 py-3">Endereço</th>
                  <th className="px-3 py-3">Desfecho</th>
                  <th className="px-3 py-3">Motivo da pendência</th>
                  <th className="py-3 pl-3">Registrado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((d) => {
                  const last = d.history.at(-1);
                  return (
                    <tr
                      key={d.id}
                      onClick={() => setSelected(d)}
                      className="cursor-pointer hover:bg-slate-50"
                    >
                      <td className="py-3 pr-3 font-mono text-xs font-semibold text-slate-700">
                        {d.orderCode}
                      </td>
                      <td className="px-3 py-3">
                        <p className="font-medium text-slate-900">{d.customerName}</p>
                        {d.phone ? <p className="text-xs text-slate-500">{d.phone}</p> : null}
                      </td>
                      <td className="px-3 py-3 text-slate-600">{d.address}</td>
                      <td className="px-3 py-3">
                        <Badge tone={desfecho(d).tone}>{desfecho(d).label}</Badge>
                      </td>
                      <td className="px-3 py-3 text-slate-600">
                        {d.issueReason ? issueLabel[d.issueReason] : "—"}
                      </td>
                      <td className="py-3 pl-3 font-mono text-xs text-slate-700">
                        {last ? `${last.at} — ${last.text}` : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected ? (
        <Card className="space-y-3 border-blue-200 bg-blue-50/30">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Detalhes do pedido {selected.orderCode} — {selected.customerName}
              </h2>
              <p className="text-xs text-slate-600">{selected.address}</p>
            </div>
            <Button variant="secondary" onClick={() => setSelected(null)} className="min-h-9 px-3 text-xs">
              Fechar
            </Button>
          </div>

          {selected.issueReason ? (
            <p className="text-xs font-medium text-orange-700">
              Motivo da pendência: {issueLabel[selected.issueReason]}
            </p>
          ) : null}

          {selected.notes ? (
            <p className="text-xs text-slate-700">
              <strong>Observações:</strong> {selected.notes}
            </p>
          ) : null}

          <div className="space-y-1">
            <p className="text-xs font-semibold text-slate-700">Histórico:</p>
            <ul className="space-y-1 text-xs text-slate-600">
              {selected.history.map((h, idx) => (
                <li key={idx}>
                  <span className="font-mono font-semibold">{h.at}</span> — {h.text}
                </li>
              ))}
            </ul>
          </div>
        </Card>
      ) : null}
    </div>
  );
}
