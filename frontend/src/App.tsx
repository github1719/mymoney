import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { ThemeProvider } from "@/hooks/useTheme";
import { AuthProvider, useAuth } from "@/features/auth/AuthContext";
import { SetupPage } from "@/features/auth/SetupPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { AppShell } from "@/components/layout/AppShell";
import { OfflineBanner } from "@/components/common/OfflineBanner";
import { HomePage } from "@/pages/HomePage";
import { TransactionsPage } from "@/pages/TransactionsPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { InvestmentsPage } from "@/pages/InvestmentsPage";
import { SettingsPage } from "@/pages/SettingsPage";

function AppRoutes() {
  const { status, loading, serverOffline, refreshAuth } = useAuth();

  if (loading && !status) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <div className="flex items-center gap-2.5 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          Loading MyMoney…
        </div>
      </div>
    );
  }

  return (
    <>
      <OfflineBanner visible={serverOffline} onRetry={() => void refreshAuth()} />
      {!status?.initialized ? (
        serverOffline ? (
          <div className="flex min-h-[70vh] items-center justify-center p-6 text-center text-sm text-muted-foreground">
            Unable to connect to the local MyMoney server. Start it with{" "}
            <code className="mx-1 rounded bg-muted px-1.5 py-0.5">scripts\start.bat</code>{" "}
            and tap Retry.
          </div>
        ) : (
          <SetupPage />
        )
      ) : !status.authenticated ? (
        <LoginPage />
      ) : (
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<HomePage />} />
            <Route path="/transactions" element={<TransactionsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/budgets" element={<ReportsPage defaultTab="budgets" />} />
            <Route path="/net-worth" element={<ReportsPage defaultTab="networth" />} />
            <Route path="/calendar" element={<ReportsPage defaultTab="calendar" />} />
            <Route path="/investments" element={<InvestmentsPage />} />
            <Route path="/accounts" element={<SettingsPage defaultTab="accounts" />} />
            <Route path="/categories" element={<SettingsPage defaultTab="categories" />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      )}
    </>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
