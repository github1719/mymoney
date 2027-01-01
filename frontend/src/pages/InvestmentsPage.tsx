import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, TrendingUp, RefreshCw, Archive } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { ApiError, apiRequest } from "@/services/api";
import { formatInrFromPaise } from "@/lib/currency";
import { invalidateFinanceQueries, todayIsoDate } from "@/lib/query";
import type { Account, Category, Investment, InvestmentSummary } from "@/types/finance";

function tooltipInr(value: unknown): string {
  const n = Number(Array.isArray(value) ? value[0] : value ?? 0);
  return formatInrFromPaise(Math.round((Number.isFinite(n) ? n : 0) * 100));
}

export function InvestmentsPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [valTarget, setValTarget] = useState<Investment | null>(null);
  const [txTarget, setTxTarget] = useState<Investment | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Create form
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [institution, setInstitution] = useState("");
  const [invested, setInvested] = useState("");
  const [currentVal, setCurrentVal] = useState("");
  const [units, setUnits] = useState("");
  const [fundingAccountId, setFundingAccountId] = useState("");
  const [invDate, setInvDate] = useState(todayIsoDate());

  // Valuation form
  const [newValuation, setNewValuation] = useState("");
  // Tx form
  const [txType, setTxType] = useState<"sip" | "buy" | "sell" | "dividend">("sip");
  const [txAmount, setTxAmount] = useState("");
  const [txUnits, setTxUnits] = useState("");
  const [txDate, setTxDate] = useState(todayIsoDate());
  const [txAccount, setTxAccount] = useState("");

  const { data: holdings = [] } = useQuery({
    queryKey: ["investments"],
    queryFn: () => apiRequest<Investment[]>("/api/v1/investments"),
  });
  const { data: summary } = useQuery({
    queryKey: ["investment-summary"],
    queryFn: () => apiRequest<InvestmentSummary>("/api/v1/investments/summary"),
  });
  const { data: invCats = [] } = useQuery({
    queryKey: ["categories", "investment"],
    queryFn: () => apiRequest<Category[]>("/api/v1/categories?group=investment"),
  });
  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/api/v1/accounts"),
  });

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/investments", {
        method: "POST",
        body: JSON.stringify({
          name,
          category_id: categoryId || invCats[0]?.id,
          institution: institution || null,
          invested_amount: invested || "0",
          current_value: currentVal || null,
          units: units || null,
          investment_date: invDate,
          funding_account_id: fundingAccountId || null,
        }),
      });
      invalidateFinanceQueries(qc);
      setShowCreate(false);
      setName("");
      setInstitution("");
      setInvested("");
      setCurrentVal("");
      setUnits("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create holding.");
    }
  };

  const handleValuation = async (e: FormEvent) => {
    e.preventDefault();
    if (!valTarget) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/investments/${valTarget.id}/valuation`, {
        method: "PATCH",
        body: JSON.stringify({ current_value: newValuation, valuation_date: todayIsoDate() }),
      });
      invalidateFinanceQueries(qc);
      setValTarget(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update valuation.");
    }
  };

  const handleRecordTx = async (e: FormEvent) => {
    e.preventDefault();
    if (!txTarget) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/investments/${txTarget.id}/transactions`, {
        method: "POST",
        body: JSON.stringify({
          tx_type: txType,
          amount: txAmount,
          tx_date: txDate,
          units: txUnits || null,
          funding_account_id: txAccount || null,
          record_account_cashflow: Boolean(txAccount),
        }),
      });
      invalidateFinanceQueries(qc);
      setTxTarget(null);
      setTxAmount("");
      setTxUnits("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record investment transaction.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Investments</h1>
          <p className="text-sm text-muted-foreground">
            Offline portfolio tracking with manual valuations. Excluded from household expenses.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm hover:opacity-95"
        >
          <Plus className="h-4 w-4" />
          Add Holding
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Portfolio KPIs */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="text-xs font-medium text-muted-foreground">Total Invested</div>
          <div className="mt-2 text-2xl font-bold tabular-nums">
            {formatInrFromPaise(summary?.total_invested_paise ?? 0)}
          </div>
        </div>
        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="text-xs font-medium text-muted-foreground">Current Valuation (Manual)</div>
          <div className="mt-2 text-2xl font-bold tabular-nums">
            {formatInrFromPaise(summary?.current_value_paise ?? 0)}
          </div>
        </div>
        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="text-xs font-medium text-muted-foreground">Unrealized Gain / Loss</div>
          <div
            className={`mt-2 text-2xl font-bold tabular-nums ${
              (summary?.unrealized_gain_paise ?? 0) >= 0
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-rose-600 dark:text-rose-400"
            }`}
          >
            {summary?.unrealized_gain_paise !== null && summary?.unrealized_gain_paise !== undefined
              ? `${summary.unrealized_gain_paise >= 0 ? "+" : ""}${formatInrFromPaise(
                  summary.unrealized_gain_paise,
                )} (${summary.unrealized_gain_pct}%)`
              : "—"}
          </div>
        </div>
      </div>

      {/* Create Holding Form */}
      {showCreate && (
        <form onSubmit={handleCreate} className="grid gap-3 rounded-2xl border bg-card p-5 shadow-sm sm:grid-cols-3">
          <input
            required
            placeholder="Holding name (e.g., Nifty 50 Index)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="h-10 rounded-xl border bg-background px-3 text-sm"
          />
          <select
            value={categoryId || invCats[0]?.id || ""}
            onChange={(e) => setCategoryId(e.target.value)}
            className="h-10 rounded-xl border bg-background px-3 text-sm"
          >
            {invCats.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <input
            placeholder="Institution (e.g., Zerodha, EPFO)"
            value={institution}
            onChange={(e) => setInstitution(e.target.value)}
            className="h-10 rounded-xl border bg-background px-3 text-sm"
          />
          <input
            inputMode="decimal"
            placeholder="Amount invested (₹)"
            value={invested}
            onChange={(e) => setInvested(e.target.value.replace(/[^0-9.]/g, ""))}
            className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums"
          />
          <input
            inputMode="decimal"
            placeholder="Current valuation (₹, optional)"
            value={currentVal}
            onChange={(e) => setCurrentVal(e.target.value.replace(/[^0-9.]/g, ""))}
            className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums"
          />
          <input
            inputMode="decimal"
            placeholder="Units (optional)"
            value={units}
            onChange={(e) => setUnits(e.target.value.replace(/[^0-9.]/g, ""))}
            className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums"
          />
          <input
            type="date"
            value={invDate}
            onChange={(e) => setInvDate(e.target.value)}
            className="h-10 rounded-xl border bg-background px-3 text-sm"
          />
          <select
            value={fundingAccountId}
            onChange={(e) => setFundingAccountId(e.target.value)}
            className="h-10 rounded-xl border bg-background px-3 text-sm"
          >
            <option value="">Don&apos;t debit account (existing holding)</option>
            {accounts.filter((a) => !a.is_liability).map((a) => (
              <option key={a.id} value={a.id}>
                Debit from {a.name}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground"
          >
            Save Holding
          </button>
        </form>
      )}

      {/* Holdings + Allocation */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border bg-card p-5 shadow-sm lg:col-span-2">
          <h2 className="mb-3 text-base font-semibold">Holdings ({holdings.length})</h2>
          {holdings.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed p-10 text-center text-sm text-muted-foreground">
              <TrendingUp className="mb-2 h-7 w-7 opacity-40" />
              No investments added yet. Add Mutual Funds, SIPs, Stocks, EPF/PF, PPF, FDs, or Gold.
            </div>
          ) : (
            <div className="divide-y">
              {holdings.map((h) => (
                <div key={h.id} className="flex flex-col justify-between gap-3 py-3.5 sm:flex-row sm:items-center">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: h.category_color }}
                      />
                      <span className="truncate font-semibold">{h.name}</span>
                      <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium">
                        {h.category_name}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-muted-foreground">
                      {h.institution ?? "Manual"} {h.units ? `· ${h.units} units` : ""}{" "}
                      {h.last_valued_at ? `· Valued ${h.last_valued_at.slice(0, 10)}` : "· Not yet valued"}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="mr-2 text-right">
                      <div className="text-sm font-bold tabular-nums">
                        {formatInrFromPaise(h.effective_value_paise)}
                      </div>
                      <div className="text-[11px] tabular-nums text-muted-foreground">
                        Inv {formatInrFromPaise(h.invested_paise)}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setTxTarget(h);
                        setTxAccount(accounts.find((a) => !a.is_liability)?.id ?? "");
                      }}
                      className="rounded-lg border px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
                    >
                      + Buy / SIP
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setValTarget(h);
                        setNewValuation((h.effective_value_paise / 100).toFixed(2));
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Value
                    </button>
                    <button
                      type="button"
                      aria-label="Archive holding"
                      onClick={async () => {
                        if (!window.confirm(`Archive "${h.name}"?`)) return;
                        await apiRequest(`/api/v1/investments/${h.id}/archive`, { method: "POST" });
                        invalidateFinanceQueries(qc);
                      }}
                      className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
                    >
                      <Archive className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <h2 className="mb-3 text-base font-semibold">Allocation</h2>
          {(summary?.allocation.length ?? 0) === 0 ? (
            <div className="flex h-48 items-center justify-center text-sm text-muted-foreground">
              No allocation data yet.
            </div>
          ) : (
            <>
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={summary!.allocation.map((a) => ({
                        name: a.category_name,
                        value: a.value_paise / 100,
                        color: a.color,
                      }))}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={44}
                      outerRadius={68}
                    >
                      {summary!.allocation.map((a) => (
                        <Cell key={a.category_id} fill={a.color} />
                      ))}
                    </Pie>
                    <Tooltip formatter={tooltipInr} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-3 space-y-1.5 text-xs">
                {summary!.allocation.map((a) => (
                  <div key={a.category_id} className="flex items-center justify-between">
                    <span className="flex items-center gap-2 font-medium">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: a.color }} />
                      {a.category_name}
                    </span>
                    <span className="tabular-nums text-muted-foreground">{a.percentage}%</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Manual Valuation Modal */}
      {valTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <form onSubmit={handleValuation} className="w-full max-w-sm space-y-4 rounded-2xl border bg-card p-6 shadow-xl">
            <h3 className="text-base font-bold">Update Valuation — {valTarget.name}</h3>
            <p className="text-xs text-muted-foreground">
              Enter current manual market value. No external prices are fetched.
            </p>
            <input
              type="text"
              inputMode="decimal"
              required
              value={newValuation}
              onChange={(e) => setNewValuation(e.target.value.replace(/[^0-9.]/g, ""))}
              className="h-11 w-full rounded-xl border bg-background px-3 text-base font-bold tabular-nums"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setValTarget(null)} className="h-9 rounded-xl border px-3 text-sm">
                Cancel
              </button>
              <button type="submit" className="h-9 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
                Save
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Record Buy/SIP/Sell Modal */}
      {txTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <form onSubmit={handleRecordTx} className="w-full max-w-sm space-y-3 rounded-2xl border bg-card p-6 shadow-xl">
            <h3 className="text-base font-bold">Record Entry — {txTarget.name}</h3>
            <select
              value={txType}
              onChange={(e) => setTxType(e.target.value as typeof txType)}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm"
            >
              <option value="sip">SIP Contribution</option>
              <option value="buy">Buy</option>
              <option value="sell">Sell</option>
              <option value="dividend">Dividend</option>
            </select>
            <input
              required
              inputMode="decimal"
              placeholder="Amount (₹)"
              value={txAmount}
              onChange={(e) => setTxAmount(e.target.value.replace(/[^0-9.]/g, ""))}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm tabular-nums"
            />
            <input
              inputMode="decimal"
              placeholder="Units (optional)"
              value={txUnits}
              onChange={(e) => setTxUnits(e.target.value.replace(/[^0-9.]/g, ""))}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm tabular-nums"
            />
            <input
              type="date"
              value={txDate}
              onChange={(e) => setTxDate(e.target.value)}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm"
            />
            <select
              value={txAccount}
              onChange={(e) => setTxAccount(e.target.value)}
              className="h-10 w-full rounded-xl border bg-background px-3 text-sm"
            >
              <option value="">Do not link to bank account</option>
              {accounts.filter((a) => !a.is_liability).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setTxTarget(null)} className="h-9 rounded-xl border px-3 text-sm">
                Cancel
              </button>
              <button type="submit" className="h-9 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
                Record
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
