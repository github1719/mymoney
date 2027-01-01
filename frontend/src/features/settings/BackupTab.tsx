import { useState, type ChangeEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileJson, FileSpreadsheet, FileText, ShieldAlert, Upload } from "lucide-react";
import { ApiError, apiRequest, apiUrl } from "@/services/api";
import { invalidateFinanceQueries } from "@/lib/query";

function getCsrfFromMe(): Promise<string> {
  return apiRequest<{ csrf_token: string }>("/api/v1/auth/me").then((r) => r.csrf_token);
}

async function downloadWithPost(url: string, body?: unknown, fallbackName = "export"): Promise<void> {
  const csrf = await getCsrfFromMe();
  const res = await fetch(apiUrl(url), {
    method: "POST",
    credentials: "include",
    headers: {
      "X-CSRF-Token": csrf,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") ?? "";
  const match = disp.match(/filename="([^"]+)"/);
  const name = match?.[1] ?? fallbackName;
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  a.click();
  URL.revokeObjectURL(href);
}

export function BackupTab() {
  const qc = useQueryClient();
  const now = new Date();
  const [encPassword, setEncPassword] = useState("");
  const [saveLocal, setSaveLocal] = useState(true);
  const [pdfYear, setPdfYear] = useState(now.getFullYear());
  const [pdfMonth, setPdfMonth] = useState(now.getMonth() + 1);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [restorePassword, setRestorePassword] = useState("");
  const [validation, setValidation] = useState<any | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const { data: history = [] } = useQuery({
    queryKey: ["backup-history"],
    queryFn: () => apiRequest<any[]>("/api/v1/backups/history"),
  });

  const handleValidate = async () => {
    if (!selectedFile) return;
    setStatusMsg(null);
    setValidation(null);
    const fd = new FormData();
    fd.append("file", selectedFile);
    if (restorePassword) fd.append("password", restorePassword);
    try {
      const res = await apiRequest<any>("/api/v1/backups/validate", { method: "POST", body: fd });
      setValidation(res);
      setStatusMsg({ type: "ok", text: `Valid backup (${res.record_count} records).` });
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof ApiError ? err.message : "Validation failed." });
    }
  };

  const handleRestore = async () => {
    if (!selectedFile) return;
    if (!window.confirm("This replaces current financial data (an automatic pre-restore backup will be saved first). Continue?")) {
      return;
    }
    setStatusMsg(null);
    const fd = new FormData();
    fd.append("file", selectedFile);
    fd.append("confirm", "true");
    if (restorePassword) fd.append("password", restorePassword);
    try {
      const res = await apiRequest<any>("/api/v1/backups/restore", { method: "POST", body: fd });
      setStatusMsg({
        type: "ok",
        text: `Restored ${res.inserted_records} records. Safety backup saved.`,
      });
      setValidation(null);
      invalidateFinanceQueries(qc);
      void qc.invalidateQueries({ queryKey: ["backup-history"] });
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof ApiError ? err.message : "Restore failed." });
    }
  };

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div
          className={`rounded-xl px-4 py-2.5 text-sm ${
            statusMsg.type === "ok"
              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
              : "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300"
          }`}
        >
          {statusMsg.text}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-2 font-semibold"><FileJson className="h-4 w-4 text-primary" /> Full JSON Backup</div>
          <input type="password" placeholder="Optional password (AES-256-GCM)" value={encPassword} onChange={(e) => setEncPassword(e.target.value)} className="h-10 w-full rounded-xl border bg-background px-3 text-sm" />
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={saveLocal} onChange={(e) => setSaveLocal(e.target.checked)} />
            Also save copy in local backups/ folder
          </label>
          <button
            type="button"
            onClick={async () => {
              try {
                await downloadWithPost("/api/v1/backups/export/json", {
                  encrypt_password: encPassword || null,
                  save_to_local: saveLocal,
                });
                void qc.invalidateQueries({ queryKey: ["backup-history"] });
                setStatusMsg({ type: "ok", text: "JSON backup created." });
              } catch (err) {
                setStatusMsg({ type: "err", text: (err as Error).message });
              }
            }}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-primary text-sm font-semibold text-primary-foreground"
          >
            <Download className="h-4 w-4" /> Export JSON
          </button>
        </section>

        <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-2 font-semibold"><FileSpreadsheet className="h-4 w-4 text-primary" /> CSV Transactions</div>
          <p className="text-xs text-muted-foreground">Spreadsheet-friendly UTF-8 export of all transactions for Excel or Numbers.</p>
          <button
            type="button"
            onClick={async () => {
              try {
                await downloadWithPost("/api/v1/backups/export/csv");
                void qc.invalidateQueries({ queryKey: ["backup-history"] });
              } catch (err) {
                setStatusMsg({ type: "err", text: (err as Error).message });
              }
            }}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl border text-sm font-semibold hover:bg-muted"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
        </section>

        <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-2 font-semibold"><FileText className="h-4 w-4 text-primary" /> PDF Report</div>
          <div className="flex gap-2">
            <input type="number" min={2000} max={2100} value={pdfYear} onChange={(e) => setPdfYear(Number(e.target.value))} className="h-10 w-24 rounded-xl border bg-background px-2 text-sm" />
            <select value={pdfMonth} onChange={(e) => setPdfMonth(Number(e.target.value))} className="h-10 flex-1 rounded-xl border bg-background px-2 text-sm">
              {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                <option key={m} value={m}>{new Date(2026, m - 1, 1).toLocaleString("en-IN", { month: "long" })}</option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={async () => {
              try {
                await downloadWithPost(`/api/v1/backups/export/pdf?year=${pdfYear}&month=${pdfMonth}`);
                void qc.invalidateQueries({ queryKey: ["backup-history"] });
              } catch (err) {
                setStatusMsg({ type: "err", text: (err as Error).message });
              }
            }}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl border text-sm font-semibold hover:bg-muted"
          >
            <Download className="h-4 w-4" /> Export PDF
          </button>
        </section>
      </div>

      {/* Restore */}
      <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
        <div className="flex items-center gap-2 font-semibold"><Upload className="h-4 w-4 text-primary" /> Validate &amp; Restore Backup</div>
        <div className="flex flex-wrap gap-2">
          <input type="file" accept=".json,application/json" onChange={(e: ChangeEvent<HTMLInputElement>) => setSelectedFile(e.target.files?.[0] ?? null)} className="text-sm" />
          <input type="password" placeholder="Decryption password (if encrypted)" value={restorePassword} onChange={(e) => setRestorePassword(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
          <button type="button" disabled={!selectedFile} onClick={() => void handleValidate()} className="h-10 rounded-xl border px-4 text-sm font-medium hover:bg-muted disabled:opacity-50">Validate</button>
          <button type="button" disabled={!validation} onClick={() => void handleRestore()} className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-rose-600 px-4 text-sm font-semibold text-white disabled:opacity-40">
            <ShieldAlert className="h-4 w-4" /> Restore Backup
          </button>
        </div>
        {validation && (
          <div className="rounded-xl bg-muted/50 p-3 text-xs">
            Schema: <strong>{validation.schema_version}</strong> · Records: <strong>{validation.record_count}</strong> · Duplicate tx IDs: <strong>{validation.duplicates.duplicate_tx_ids}</strong>
          </div>
        )}
      </section>

      <section className="rounded-2xl border bg-card p-5 shadow-sm">
        <h2 className="mb-3 text-base font-semibold">Recent Backup History</h2>
        {history.length === 0 ? (
          <p className="text-sm text-muted-foreground">No backups exported yet.</p>
        ) : (
          <div className="divide-y text-xs">
            {history.map((h: any) => (
              <div key={h.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div>
                  <span className="font-semibold">{h.file_name}</span>
                  <span className="ml-2 rounded-full bg-muted px-2 py-0.5 uppercase text-[10px]">{h.backup_type}</span>
                </div>
                <span className="text-muted-foreground">{h.created_at.slice(0, 19).replace("T", " ")}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
