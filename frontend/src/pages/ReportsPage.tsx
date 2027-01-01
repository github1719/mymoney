import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Plus,
  SkipForward,
  Trash2,
  Camera,
} from "lucide-react";
import { apiRequest } from "@/services/api";
import { formatInrCompact, formatInrFromPaise } from "@/lib/currency";
import { invalidateFinanceQueries, todayIsoDate } from "@/lib/query";
import type { Account, BudgetsMonthResponse, Category, RecurringRule } from "@/types/finance";

type TabKey = "analytics" | "budgets" | "networth" | "calendar";

function tooltipInr(value: unknown): string {
  const n = Number(Array.isArray(value) ? value[0] : value ?? 0);
  return formatInrFromPaise(Math.round((Number.isFinite(n) ? n : 0) * 100));
}

export function ReportsPage({ defaultTab = "analytics" }: { defaultTab?: TabKey }) {
  const qc = useQueryClient();
  const now = new Date();
  const [tab, setTab] = useState<TabKey>(defaultTab);
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);

  // Budget form state
  const [overallLimit, setOverallLimit] = useState("");
  const [catBudgetId, setCatBudgetId] = useState("");
  const [catLimit, setCatLimit] = useState("");

  // Asset/Liability forms
  const [assetName, setAssetName] = useState("");
  const [assetValue, setAssetValue] = useState("");
  const [liabName, setLiabName] = useState("");
  const [liabOutstanding, setLiabOutstanding] = useState("");

  // Recurring form
  const [recTitle, setRecTitle] = useState("");
  const [recType, setRecType] = useState<"expense" | "income" | "investment">("expense");
  const [recAmount, setRecAmount] = useState("");
  const [recFreq, setRecFreq] = useState<"daily" | "weekly" | "monthly" | "yearly">("monthly");
  const [recStart, setRecStart] = useState(todayIsoDate());
  const [recAccountId, setRecAccountId] = useState("");
  const [recCategoryId, setRecCategoryId] = useState("");

  const shiftMonth = (delta: number) => {
    const t = year * 12 + (month - 1) + delta;
    setYear(Math.floor(t / 12));
    setMonth((t % 12) + 1);
  };

  const { data: overview } = useQuery({
    queryKey: ["reports", year, month],
    queryFn: () =>
      apiRequest<any>(`/api/v1/reports/overview?year=${year}&month=${month}`),
    enabled: tab === "analytics",
  });

  const { data: budgets } = useQuery({
    queryKey: ["budgets", year, month],
    queryFn: () =>
      apiRequest<BudgetsMonthResponse>(`/api/v1/budgets?year=${year}&month=${month}`),
    enabled: tab === "budgets",
  });
  const { data: budgetHistory = [] } = useQuery({
    queryKey: ["budget-history", year, month],
    queryFn: () =>
      apiRequest<any[]>(`/api/v1/budgets/history?year=${year}&month=${month}&months=6`),
    enabled: tab === "budgets",
  });
  const { data: expenseCats = [] } = useQuery({
    queryKey: ["categories", "expense"],
    queryFn: () => apiRequest<Category[]>("/api/v1/categories?group=expense"),
  });
  const { data: allCats = [] } = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/api/v1/categories"),
  });
  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/api/v1/accounts"),
  });

  const { data: nw } = useQuery({
    queryKey: ["net-worth"],
    queryFn: () => apiRequest<any>("/api/v1/net-worth/summary"),
    enabled: tab === "networth",
  });
  const { data: nwHistory = [] } = useQuery({
    queryKey: ["net-worth-history"],
    queryFn: () => apiRequest<any[]>("/api/v1/net-worth/history"),
    enabled: tab === "networth",
  });
  const { data: assets = [] } = useQuery({
    queryKey: ["assets"],
    queryFn: () => apiRequest<any[]>("/api/v1/assets"),
    enabled: tab === "networth",
  });
  const { data: liabilities = [] } = useQuery({
    queryKey: ["liabilities"],
    queryFn: () => apiRequest<any[]>("/api/v1/liabilities"),
    enabled: tab === "networth",
  });

  const { data: recurring = [] } = useQuery({
    queryKey: ["recurring"],
    queryFn: () => apiRequest<RecurringRule[]>("/api/v1/recurring"),
    enabled: tab === "calendar",
  });
  const { data: cal } = useQuery({
    queryKey: ["calendar", year, month],
    queryFn: () => apiRequest<any>(`/api/v1/calendar?year=${year}&month=${month}`),
    enabled: tab === "calendar",
  });

  const monthLabel = new Date(year, month - 1, 1).toLocaleString("en-IN", {
    month: "long",
    year: "numeric",
  });

  const handleSaveOverallBudget = async (e: FormEvent) => {
    e.preventDefault();
    if (!overallLimit) return;
    await apiRequest("/api/v1/budgets/overall", {
      method: "PUT",
      body: JSON.stringify({ year, month, limit_amount: overallLimit, alert_threshold_pct: 80 }),
    });
    setOverallLimit("");
    invalidateFinanceQueries(qc);
  };

  const handleSaveCategoryBudget = async (e: FormEvent) => {
    e.preventDefault();
    const cid = catBudgetId || expenseCats[0]?.id;
    if (!cid || !catLimit) return;
    await apiRequest(`/api/v1/budgets/category/${cid}`, {
      method: "PUT",
      body: JSON.stringify({ year, month, limit_amount: catLimit, alert_threshold_pct: 80 }),
    });
    setCatLimit("");
    invalidateFinanceQueries(qc);
  };

  const handleAddAsset = async (e: FormEvent) => {
    e.preventDefault();
    await apiRequest("/api/v1/assets", {
      method: "POST",
      body: JSON.stringify({ name: assetName, current_value: assetValue, asset_type: "other" }),
    });
    setAssetName("");
    setAssetValue("");
    invalidateFinanceQueries(qc);
  };

  const handleAddLiability = async (e: FormEvent) => {
    e.preventDefault();
    await apiRequest("/api/v1/liabilities", {
      method: "POST",
      body: JSON.stringify({ name: liabName, outstanding: liabOutstanding, liability_type: "other" }),
    });
    setLiabName("");
    setLiabOutstanding("");
    invalidateFinanceQueries(qc);
  };

  const handleAddRecurring = async (e: FormEvent) => {
    e.preventDefault();
    const accId = recAccountId || accounts[0]?.id;
    if (!accId) return;
    await apiRequest("/api/v1/recurring", {
      method: "POST",
      body: JSON.stringify({
        title: recTitle,
        transaction_type: recType,
        amount: recAmount,
        frequency: recFreq,
        start_date: recStart,
        account_id: accId,
        category_id: recCategoryId || null,
      }),
    });
    setRecTitle("");
    setRecAmount("");
    invalidateFinanceQueries(qc);
  };

  const tabs: { id: TabKey; label: string }[] = [
    { id: "analytics", label: "Analytics" },
    { id: "budgets", label: "Budgets" },
    { id: "networth", label: "Net Worth" },
    { id: "calendar", label: "Recurring & Calendar" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Reports &amp; Planning</h1>
          <p className="text-sm text-muted-foreground">
            Analytics, budgets, net worth &amp; recurring financial calendar.
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-xl border bg-card p-1 shadow-sm w-fit">
          <button type="button" onClick={() => shiftMonth(-1)} className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-muted">
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="min-w-[130px] text-center text-sm font-semibold">{monthLabel}</span>
          <button type="button" onClick={() => shiftMonth(1)} className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-muted">
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl bg-muted p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${
              tab === t.id
                ? "bg-card text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* ANALYTICS */}
      {tab === "analytics" && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border bg-card p-5">
              <div className="text-xs text-muted-foreground">Month vs {overview?.prev_label ?? "Prev"}</div>
              <div className="mt-2 text-xl font-bold tabular-nums">
                {formatInrFromPaise(overview?.month_totals?.expense_paise ?? 0)}
              </div>
              <div className="text-xs text-muted-foreground">
                Previous: {formatInrFromPaise(overview?.prev_month_totals?.expense_paise ?? 0)}
              </div>
            </div>
            <div className="rounded-2xl border bg-card p-5">
              <div className="text-xs text-muted-foreground">Yearly Expenses ({year})</div>
              <div className="mt-2 text-xl font-bold tabular-nums text-rose-600 dark:text-rose-400">
                {formatInrFromPaise(overview?.year_totals?.expense_paise ?? 0)}
              </div>
            </div>
            <div className="rounded-2xl border bg-card p-5">
              <div className="text-xs text-muted-foreground">Yearly Income ({year})</div>
              <div className="mt-2 text-xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                {formatInrFromPaise(overview?.year_totals?.income_paise ?? 0)}
              </div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="mb-3 text-base font-semibold">Monthly Income vs Expense ({year})</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={(overview?.monthly_series ?? []).map((p: any) => ({
                      label: p.label,
                      income: p.income_paise / 100,
                      expense: p.expense_paise / 100,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatInrCompact(Number(v) * 100)} />
                    <Tooltip formatter={tooltipInr} />
                    <Bar dataKey="income" name="Income" fill="#10b981" radius={[5, 5, 0, 0]} />
                    <Bar dataKey="expense" name="Expenses" fill="#f43f5e" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="mb-3 text-base font-semibold">Weekly Spending (Last 8 Weeks)</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={(overview?.weekly_spending ?? []).map((p: any) => ({
                      label: p.label,
                      expense: p.expense_paise / 100,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatInrCompact(Number(v) * 100)} />
                    <Tooltip formatter={tooltipInr} />
                    <Bar dataKey="expense" name="Weekly Expense" fill="#6366f1" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold">Savings Rate Trend ({year})</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={overview?.monthly_series ?? []}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} unit="%" />
                  <Tooltip />
                  <Line type="monotone" dataKey="savings_rate_pct" name="Savings Rate (%)" stroke="#10b981" strokeWidth={2.5} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      )}

      {/* BUDGETS */}
      {tab === "budgets" && (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <form onSubmit={handleSaveOverallBudget} className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="text-base font-semibold">Overall Monthly Budget</h2>
              {budgets?.overall && (
                <div className="space-y-1.5 rounded-xl bg-muted/50 p-3 text-sm">
                  <div className="flex justify-between">
                    <span>Spent: {formatInrFromPaise(budgets.overall.spent_paise)}</span>
                    <span className="font-semibold">Limit: {formatInrFromPaise(budgets.overall.limit_paise)}</span>
                  </div>
                  <div className="h-2.5 overflow-hidden rounded-full bg-muted">
                    <div
                      className={`h-full ${
                        budgets.overall.status === "exceeded"
                          ? "bg-rose-500"
                          : budgets.overall.status === "warning"
                            ? "bg-amber-500"
                            : "bg-emerald-500"
                      }`}
                      style={{ width: `${Math.min(100, budgets.overall.utilization_pct)}%` }}
                    />
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {budgets.overall.utilization_pct}% used · Remaining: {formatInrFromPaise(budgets.overall.remaining_paise)}
                  </div>
                </div>
              )}
              <div className="flex gap-2">
                <input
                  inputMode="decimal"
                  required
                  placeholder="Monthly limit (₹)"
                  value={overallLimit}
                  onChange={(e) => setOverallLimit(e.target.value.replace(/[^0-9.]/g, ""))}
                  className="h-10 flex-1 rounded-xl border bg-background px-3 text-sm tabular-nums"
                />
                <button type="submit" className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
                  Save
                </button>
              </div>
            </form>

            <form onSubmit={handleSaveCategoryBudget} className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="text-base font-semibold">Category Budget</h2>
              <div className="flex flex-wrap gap-2">
                <select
                  value={catBudgetId || expenseCats[0]?.id || ""}
                  onChange={(e) => setCatBudgetId(e.target.value)}
                  className="h-10 flex-1 rounded-xl border bg-background px-3 text-sm"
                >
                  {expenseCats.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <input
                  inputMode="decimal"
                  required
                  placeholder="Limit (₹)"
                  value={catLimit}
                  onChange={(e) => setCatLimit(e.target.value.replace(/[^0-9.]/g, ""))}
                  className="h-10 w-32 rounded-xl border bg-background px-3 text-sm tabular-nums"
                />
                <button type="submit" className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
                  Set
                </button>
              </div>
              <p className="text-xs text-muted-foreground">
                Investments and internal transfers are automatically excluded from all household budgets.
              </p>
            </form>
          </div>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold">Category Limits ({monthLabel})</h2>
            {(budgets?.categories.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">No category-specific budgets set for this month.</p>
            ) : (
              <div className="space-y-3">
                {budgets!.categories.map((b) => (
                  <div key={b.id} className="rounded-xl border p-3.5">
                    <div className="flex items-center justify-between text-sm">
                      <span className="font-semibold">{b.category_name}</span>
                      <div className="flex items-center gap-3">
                        <span className="tabular-nums text-xs text-muted-foreground">
                          {formatInrFromPaise(b.spent_paise)} / {formatInrFromPaise(b.limit_paise)} ({b.utilization_pct}%)
                        </span>
                        <button
                          type="button"
                          onClick={async () => {
                            await apiRequest(`/api/v1/budgets/${b.id}`, { method: "DELETE" });
                            invalidateFinanceQueries(qc);
                          }}
                          className="text-muted-foreground hover:text-red-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted">
                      <div
                        className={`h-full ${
                          b.status === "exceeded" ? "bg-rose-500" : b.status === "warning" ? "bg-amber-500" : "bg-emerald-500"
                        }`}
                        style={{ width: `${Math.min(100, b.utilization_pct)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold">Budget Performance History (6 Months)</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={budgetHistory.map((h: any) => ({
                    label: h.label,
                    limit: h.limit_paise / 100,
                    spent: h.spent_paise / 100,
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatInrCompact(Number(v) * 100)} />
                  <Tooltip formatter={tooltipInr} />
                  <Bar dataKey="limit" name="Budget Limit" fill="#94a3b8" radius={[5, 5, 0, 0]} />
                  <Bar dataKey="spent" name="Actual Spent" fill="#f43f5e" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      )}

      {/* NET WORTH */}
      {tab === "networth" && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border bg-card p-5">
              <div className="text-xs text-muted-foreground">Total Assets</div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                {formatInrFromPaise(nw?.total_assets_paise ?? 0)}
              </div>
            </div>
            <div className="rounded-2xl border bg-card p-5">
              <div className="text-xs text-muted-foreground">Total Liabilities</div>
              <div className="mt-2 text-2xl font-bold tabular-nums text-rose-600 dark:text-rose-400">
                {formatInrFromPaise(nw?.total_liabilities_paise ?? 0)}
              </div>
            </div>
            <div className="flex flex-col justify-between rounded-2xl border bg-card p-5">
              <div>
                <div className="text-xs text-muted-foreground">Net Worth (Assets − Liabilities)</div>
                <div className="mt-2 text-2xl font-bold tabular-nums">
                  {formatInrFromPaise(nw?.net_worth_paise ?? 0)}
                </div>
              </div>
              <button
                type="button"
                onClick={async () => {
                  await apiRequest("/api/v1/net-worth/snapshot", { method: "POST" });
                  invalidateFinanceQueries(qc);
                }}
                className="mt-3 inline-flex h-8 w-fit items-center gap-1.5 rounded-lg border px-3 text-xs font-semibold hover:bg-muted"
              >
                <Camera className="h-3.5 w-3.5" />
                Save Monthly Snapshot
              </button>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="text-base font-semibold">Manual Assets</h2>
              <form onSubmit={handleAddAsset} className="flex flex-wrap gap-2">
                <input required placeholder="Asset name (Property, Gold)" value={assetName} onChange={(e) => setAssetName(e.target.value)} className="h-9 flex-1 rounded-lg border bg-background px-3 text-sm" />
                <input required inputMode="decimal" placeholder="₹" value={assetValue} onChange={(e) => setAssetValue(e.target.value.replace(/[^0-9.]/g, ""))} className="h-9 w-28 rounded-lg border bg-background px-2 text-sm tabular-nums" />
                <button type="submit" className="h-9 rounded-lg bg-primary px-3 text-xs font-semibold text-primary-foreground">Add</button>
              </form>
              <div className="divide-y text-sm">
                <div className="flex justify-between py-2 text-muted-foreground">
                  <span>Liquid Bank/Cash/UPI (auto)</span>
                  <span className="tabular-nums">{formatInrFromPaise(nw?.assets_accounts_paise ?? 0)}</span>
                </div>
                <div className="flex justify-between py-2 text-muted-foreground">
                  <span>Investments Portfolio (auto)</span>
                  <span className="tabular-nums">{formatInrFromPaise(nw?.assets_investments_paise ?? 0)}</span>
                </div>
                {assets.map((a: any) => (
                  <div key={a.id} className="flex items-center justify-between py-2">
                    <span>{a.name}</span>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold tabular-nums">{formatInrFromPaise(a.current_value_paise)}</span>
                      <button type="button" onClick={async () => { await apiRequest(`/api/v1/assets/${a.id}`, { method: "DELETE" }); invalidateFinanceQueries(qc); }} className="text-muted-foreground hover:text-red-600"><Trash2 className="h-3.5 w-3.5" /></button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
              <h2 className="text-base font-semibold">Manual Liabilities</h2>
              <form onSubmit={handleAddLiability} className="flex flex-wrap gap-2">
                <input required placeholder="Loan name (Home, Car)" value={liabName} onChange={(e) => setLiabName(e.target.value)} className="h-9 flex-1 rounded-lg border bg-background px-3 text-sm" />
                <input required inputMode="decimal" placeholder="₹" value={liabOutstanding} onChange={(e) => setLiabOutstanding(e.target.value.replace(/[^0-9.]/g, ""))} className="h-9 w-28 rounded-lg border bg-background px-2 text-sm tabular-nums" />
                <button type="submit" className="h-9 rounded-lg bg-primary px-3 text-xs font-semibold text-primary-foreground">Add</button>
              </form>
              <div className="divide-y text-sm">
                <div className="flex justify-between py-2 text-muted-foreground">
                  <span>Credit Card Outstanding (auto)</span>
                  <span className="tabular-nums">{formatInrFromPaise(nw?.liabilities_cc_paise ?? 0)}</span>
                </div>
                {liabilities.map((l: any) => (
                  <div key={l.id} className="flex items-center justify-between py-2">
                    <span>{l.name}</span>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold tabular-nums text-rose-600 dark:text-rose-400">{formatInrFromPaise(l.outstanding_paise)}</span>
                      <button type="button" onClick={async () => { await apiRequest(`/api/v1/liabilities/${l.id}`, { method: "DELETE" }); invalidateFinanceQueries(qc); }} className="text-muted-foreground hover:text-red-600"><Trash2 className="h-3.5 w-3.5" /></button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold">Net Worth History</h2>
            {nwHistory.length === 0 ? (
              <p className="text-sm text-muted-foreground">Click &ldquo;Save Monthly Snapshot&rdquo; to start tracking net worth over time.</p>
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={nwHistory.map((r: any) => ({ label: r.snapshot_month, nw: r.net_worth_paise / 100 }))}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatInrCompact(Number(v) * 100)} />
                    <Tooltip formatter={tooltipInr} />
                    <Line type="monotone" dataKey="nw" name="Net Worth" stroke="#10b981" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>
        </div>
      )}

      {/* RECURRING & CALENDAR */}
      {tab === "calendar" && (
        <div className="space-y-6">
          <form onSubmit={handleAddRecurring} className="grid gap-2.5 rounded-2xl border bg-card p-5 shadow-sm sm:grid-cols-4">
            <input required placeholder="Title (Rent, Salary, SIP)" value={recTitle} onChange={(e) => setRecTitle(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
            <select value={recType} onChange={(e) => setRecType(e.target.value as typeof recType)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              <option value="expense">Expense</option>
              <option value="income">Income</option>
              <option value="investment">Investment / SIP</option>
            </select>
            <input required inputMode="decimal" placeholder="Amount (₹)" value={recAmount} onChange={(e) => setRecAmount(e.target.value.replace(/[^0-9.]/g, ""))} className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums" />
            <select value={recFreq} onChange={(e) => setRecFreq(e.target.value as typeof recFreq)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              <option value="monthly">Monthly</option>
              <option value="weekly">Weekly</option>
              <option value="daily">Daily</option>
              <option value="yearly">Yearly</option>
            </select>
            <input type="date" value={recStart} onChange={(e) => setRecStart(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
            <select value={recAccountId || accounts[0]?.id || ""} onChange={(e) => setRecAccountId(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
            <select value={recCategoryId} onChange={(e) => setRecCategoryId(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              <option value="">Category (optional)</option>
              {allCats.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.group_type})</option>)}
            </select>
            <button type="submit" className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
              <Plus className="h-4 w-4" /> Add Rule
            </button>
          </form>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold">Recurring Rules</h2>
            {recurring.length === 0 ? (
              <p className="text-sm text-muted-foreground">No recurring rules yet.</p>
            ) : (
              <div className="divide-y">
                {recurring.map((r) => (
                  <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                    <div>
                      <div className="font-semibold">{r.title} <span className="ml-1 rounded-full bg-muted px-2 py-0.5 text-[10px] capitalize">{r.frequency}</span></div>
                      <div className="text-xs text-muted-foreground">Next due: {r.next_due_date} · {r.account_name} · {r.transaction_type}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold tabular-nums">{formatInrFromPaise(r.amount_paise)}</span>
                      <button type="button" onClick={async () => { await apiRequest(`/api/v1/recurring/${r.id}/post`, { method: "POST" }); invalidateFinanceQueries(qc); }} className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white">
                        <Check className="h-3.5 w-3.5" /> Post
                      </button>
                      <button type="button" onClick={async () => { await apiRequest(`/api/v1/recurring/${r.id}/skip`, { method: "POST" }); invalidateFinanceQueries(qc); }} className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-xs">
                        <SkipForward className="h-3.5 w-3.5" /> Skip
                      </button>
                      <button type="button" onClick={async () => { await apiRequest(`/api/v1/recurring/${r.id}`, { method: "DELETE" }); invalidateFinanceQueries(qc); }} className="p-1 text-muted-foreground hover:text-red-600">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border bg-card p-5 shadow-sm">
            <div className="mb-3 flex items-center gap-2">
              <CalendarDays className="h-4 w-4 text-primary" />
              <h2 className="text-base font-semibold">Financial Calendar ({monthLabel})</h2>
            </div>
            {(cal?.days?.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">No posted or scheduled entries in this month.</p>
            ) : (
              <div className="space-y-3">
                {cal.days.map((d: any) => (
                  <div key={d.date} className="rounded-xl border p-3.5">
                    <div className="mb-2 text-xs font-bold uppercase tracking-wide text-muted-foreground">{d.date}</div>
                    <div className="space-y-1.5 text-sm">
                      {d.scheduled.map((s: any, i: number) => (
                        <div key={`s-${i}`} className="flex items-center justify-between rounded-lg bg-amber-50 px-3 py-1.5 text-xs dark:bg-amber-950/30">
                          <span><strong>Scheduled:</strong> {s.title}</span>
                          <span className="font-semibold tabular-nums">{formatInrFromPaise(s.amount_paise)}</span>
                        </div>
                      ))}
                      {d.posted.map((p: any) => (
                        <div key={p.id} className="flex items-center justify-between rounded-lg bg-muted/40 px-3 py-1.5 text-xs">
                          <span>{p.description} <span className="text-muted-foreground">({p.transaction_type})</span></span>
                          <span className="font-semibold tabular-nums">{formatInrFromPaise(p.amount_paise)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
