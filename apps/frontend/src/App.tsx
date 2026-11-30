import { useEffect, useSyncExternalStore } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminLayout } from "@/components/layout/AdminLayout";
import DashboardPage from "@/pages/DashboardPage";
import DeliveriesPage from "@/pages/DeliveriesPage";
import DriverPage from "@/pages/DriverPage";
import HistoryPage from "@/pages/HistoryPage";
import LoginPage from "@/pages/LoginPage";
import RoutePage from "@/pages/RoutePage";
import { USE_MOCK } from "@/services/config";
import { getToken, onAuthChange } from "@/services/session";
import { useAppStore } from "@/store/useAppStore";

export default function App() {
  const refresh = useAppStore((s) => s.refresh);
  // Modo mock (protótipo) não chama a API, então não pede login.
  const token = useSyncExternalStore(onAuthChange, getToken);
  const autenticado = USE_MOCK || token !== null;

  // Ao abrir o app, busca os dados uma vez — somente com sessão válida.
  useEffect(() => {
    if (autenticado) {
      void refresh();
    }
  }, [autenticado, refresh]);

  if (!autenticado) {
    return <LoginPage />;
  }

  return (
    <BrowserRouter>
      <Routes>
        {/* Telas do lojista: compartilham a sidebar (AdminLayout) */}
        <Route element={<AdminLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="entregas" element={<DeliveriesPage />} />
          <Route path="rota" element={<RoutePage />} />
          <Route path="historico" element={<HistoryPage />} />
        </Route>
        {/* Tela do entregador: layout próprio, sem sidebar */}
        <Route path="/entregador" element={<DriverPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
