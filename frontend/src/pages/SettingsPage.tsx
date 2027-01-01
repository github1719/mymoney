import { useEffect, useState, type FormEvent } from "react";
import {
  Sun,
  Moon,
  Monitor,
  KeyRound,
  Grid3X3,
  Laptop,
  Smartphone,
  LogOut,
  Trash2,
} from "lucide-react";
import { useTheme, type ThemeMode } from "@/hooks/useTheme";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiError, apiRequest } from "@/services/api";
import { AccountsTab } from "@/features/settings/AccountsTab";
import { CategoriesTab } from "@/features/settings/CategoriesTab";
import { BackupTab } from "@/features/settings/BackupTab";
import { NetworkTab } from "@/features/settings/NetworkTab";
import type { AuthUserInfo, SessionInfo } from "@/types/auth";

type SettingsTab = "security" | "accounts" | "categories" | "backup" | "network";

export function SettingsPage({ defaultTab = "security" }: { defaultTab?: SettingsTab }) {
  const { theme, setTheme } = useTheme();
  const { user, setUser, logout } = useAuth();
  const [tab, setTab] = useState<SettingsTab>(defaultTab);

  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [sessionsError, setSessionsError] = useState<string | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [passwordMsg, setPasswordMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [savingPassword, setSavingPassword] = useState(false);

  const [pinPassword, setPinPassword] = useState("");
  const [newPin, setNewPin] = useState("");
  const [pinMsg, setPinMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [savingPin, setSavingPin] = useState(false);

  const loadSessions = async () => {
    try {
      const list = await apiRequest<SessionInfo[]>("/api/v1/auth/sessions");
      setSessions(list);
      setSessionsError(null);
    } catch (err) {
      setSessionsError(err instanceof ApiError ? err.message : "Failed to load sessions.");
    }
  };

  useEffect(() => {
    if (tab === "security") void loadSessions();
  }, [tab]);

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault();
    setPasswordMsg(null);
    if (newPassword.length < 8) {
      setPasswordMsg({ type: "err", text: "New password must be at least 8 characters." });
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPasswordMsg({ type: "err", text: "New passwords do not match." });
      return;
    }
    setSavingPassword(true);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/password", {
        method: "PUT",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setPasswordMsg({ type: "ok", text: res.message });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      void loadSessions();
    } catch (err) {
      setPasswordMsg({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not update password.",
      });
    } finally {
      setSavingPassword(false);
    }
  };

  const handlePinSave = async (enabled: boolean) => {
    setPinMsg(null);
    if (!pinPassword) {
      setPinMsg({ type: "err", text: "Enter your current password to modify Quick PIN." });
      return;
    }
    if (enabled && !/^\d{4,6}$/.test(newPin)) {
      setPinMsg({ type: "err", text: "PIN must be 4 to 6 digits." });
      return;
    }
    setSavingPin(true);
    try {
      const updated = await apiRequest<AuthUserInfo>("/api/v1/auth/pin", {
        method: "PUT",
        body: JSON.stringify({
          current_password: pinPassword,
          enabled,
          pin: enabled ? newPin : null,
        }),
      });
      setUser(updated);
      setPinPassword("");
      setNewPin("");
      setPinMsg({
        type: "ok",
        text: enabled ? "Quick PIN updated and enabled." : "Quick PIN disabled.",
      });
    } catch (err) {
      setPinMsg({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not update Quick PIN.",
      });
    } finally {
      setSavingPin(false);
    }
  };

  const handleRevokeSession = async (id: string) => {
    try {
      await apiRequest(`/api/v1/auth/sessions/${id}`, { method: "DELETE" });
      await loadSessions();
    } catch (err) {
      setSessionsError(err instanceof ApiError ? err.message : "Failed to revoke session.");
    }
  };

  const tabs: { id: SettingsTab; label: string }[] = [
    { id: "security", label: "Security & Theme" },
    { id: "accounts", label: "Accounts & Cards" },
    { id: "categories", label: "Categories" },
    { id: "backup", label: "Backup & Restore" },
    { id: "network", label: "Network" },
  ];

  const themeOptions: { value: ThemeMode; label: string; icon: typeof Sun }[] = [
    { value: "light", label: "Light", icon: Sun },
    { value: "dark", label: "Dark", icon: Moon },
    { value: "system", label: "System", icon: Monitor },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">
          Security, accounts, categories, backups &amp; private remote access.
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5 rounded-2xl bg-muted p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition sm:text-sm ${
              tab === t.id
                ? "bg-card text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "accounts" && <AccountsTab />}
      {tab === "categories" && <CategoriesTab />}
      {tab === "backup" && <BackupTab />}
      {tab === "network" && <NetworkTab />}

      {tab === "security" && (
        <div className="space-y-6">
          <section className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
            <h2 className="text-base font-semibold">Appearance</h2>
            <div className="mt-4 grid max-w-sm grid-cols-3 gap-2 rounded-xl bg-muted p-1">
              {themeOptions.map(({ value, label, icon: Icon }) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setTheme(value)}
                  className={`flex h-10 items-center justify-center gap-1.5 rounded-lg text-sm font-medium transition ${
                    theme === value
                      ? "bg-card text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </button>
              ))}
            </div>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-primary" />
                <h2 className="text-base font-semibold">Change Password</h2>
              </div>
              <form onSubmit={handlePasswordChange} className="mt-4 space-y-3">
                {passwordMsg && (
                  <div className={`rounded-xl px-3 py-2 text-sm ${passwordMsg.type === "ok" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" : "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300"}`}>
                    {passwordMsg.text}
                  </div>
                )}
                <input type="password" placeholder="Current password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm" required />
                <input type="password" placeholder="New password (min 8 characters)" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm" required />
                <input type="password" placeholder="Confirm new password" value={confirmNewPassword} onChange={(e) => setConfirmNewPassword(e.target.value)} className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm" required />
                <button type="submit" disabled={savingPassword} className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-60">
                  {savingPassword ? "Updating…" : "Update Password"}
                </button>
              </form>
            </section>

            <section className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Grid3X3 className="h-4 w-4 text-primary" />
                  <h2 className="text-base font-semibold">Quick PIN</h2>
                </div>
                <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${user?.pin_enabled ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300" : "bg-muted text-muted-foreground"}`}>
                  {user?.pin_enabled ? "Enabled" : "Off"}
                </span>
              </div>
              <div className="mt-4 space-y-3">
                {pinMsg && (
                  <div className={`rounded-xl px-3 py-2 text-sm ${pinMsg.type === "ok" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" : "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300"}`}>
                    {pinMsg.text}
                  </div>
                )}
                <input type="password" placeholder="Current password" value={pinPassword} onChange={(e) => setPinPassword(e.target.value)} className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm" />
                <input type="password" inputMode="numeric" maxLength={6} placeholder="New 4–6 digit PIN" value={newPin} onChange={(e) => setNewPin(e.target.value.replace(/\D/g, ""))} className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm tracking-widest" />
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={savingPin} onClick={() => void handlePinSave(true)} className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
                    {user?.pin_enabled ? "Change PIN" : "Enable PIN"}
                  </button>
                  {user?.pin_enabled && (
                    <button type="button" disabled={savingPin} onClick={() => void handlePinSave(false)} className="h-10 rounded-xl border px-4 text-sm">
                      Disable PIN
                    </button>
                  )}
                </div>
              </div>
            </section>
          </div>

          <section className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold">Active Sessions</h2>
              <button type="button" onClick={() => void logout()} className="inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-xs font-medium hover:bg-muted">
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </button>
            </div>
            {sessionsError && <p className="mt-3 text-sm text-red-600">{sessionsError}</p>}
            <div className="mt-4 divide-y rounded-xl border">
              {sessions.map((s) => (
                <div key={s.id} className="flex items-center justify-between gap-3 p-3.5">
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                      {s.is_remote ? <Smartphone className="h-4 w-4" /> : <Laptop className="h-4 w-4" />}
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 text-sm font-medium">
                        <span className="truncate">{s.device_label ?? "Browser session"}</span>
                        {s.is_current && <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold text-primary">This device</span>}
                      </div>
                      <div className="truncate text-xs text-muted-foreground">{s.ip_address ?? "local"} · {s.is_remote ? "Remote" : "Local"}</div>
                    </div>
                  </div>
                  {!s.is_current && (
                    <button type="button" onClick={() => void handleRevokeSession(s.id)} className="rounded-lg p-2 text-muted-foreground hover:text-red-600">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
