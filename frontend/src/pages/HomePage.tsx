import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  ArrowDownLeft,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  PiggyBank,
  Plus,
  RefreshCw,
  TrendingUp,
  Wallet,
  CalendarDays,
  AlertTriangle,
  ArrowLeftRight,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "@/services/api";
import { formatInrCompact, formatInrFromPaise } from "@/lib/currency";
import type { DashboardResponse, RecentTransactionItem } from "@/types/dashboard";

const TX_TYPE_META: Record<
  string,
  { label: string; sign: string; colorClass: string; badgeClass: string }
> = {
  expense: {
    label: "Expense",
    sign: "-",
    colorClass: "text-rose-600 dark:text-rose-400",
    badgeClass: "bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
  },
  income: {
    label: "Income",
    sign: "+",
    colorClass: "text-emerald-600 dark:text-emerald-400",
    badgeClass: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  },
  refund: {
    label: "Refund",
    sign: "+",
    colorClass: "text-teal-600 dark:text-teal-400",
    badgeClass: "bg-teal-100 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300",
  },
  reimbursement: {
    label: "Reimbursement",
    sign: "+",
    colorClass: "text-teal-600 dark:text-teal-400",
    badgeClass: "bg-teal-100 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300",
  },
  investment: {
    label: "Investment",
    sign: "",
    colorClass: "text-indigo-600 dark:text-indigo-400",
    badgeClass: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
  },
  transfer: {
    label: "Transfer",
    sign: "",
    colorClass: "text-slate-600 dark:text-slate-300",
    badgeClass: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  },
};

function txBadgeLabel(tx: RecentTransactionItem): string {
  if (tx.transaction_type === "transfer" && tx.transfer_subtype === "cc_payment") {
    return "CC Payment";
  }
  return TX_TYPE_META[tx.transaction_type]?.label ?? tx.transaction_type;
}

function formatTooltipInr(value: unknown): string {
  const num = Number(Array.isArray(value) ? value[0] : value ?? 0);
  return formatInrFromPaise(Math.round((Number.isFinite(num) ? num : 0) * 100));
}

export function HomePage() {
  const now = new Date();
  const [scope, setScope] = useState<"month" | "year">("month");
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);

  const queryKey = ["dashboard", scope, year, scope === "month" ? month : null] as const;

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey,
    queryFn: () => {
      const params = new URLSearchParams({ scope, year: String(year) });
      if (scope === "month") params.set("month", String(month));
      return apiRequest<DashboardResponse>(`/api/v1/dashboard?${params.toString()}`);
    },
  });

  const shiftPeriod = (delta: number) => {
    if (scope === "year") {
      setYear((y) => y + delta);
      return;
    }
    const total = year * 12 + (month - 1) + delta;
    setYear(Math.floor(total / 12));
    setMonth((total % 12) + 1);
  };

  const resetToToday = () => {
    const t = new Date();
    setYear(t.getFullYear());
    setMonth(t.getMonth() + 1);
  };

  const kpis = data?.kpis;
  const budget = data?.budget;
  const inv = data?.investment_summary;

  return (
    <div className="space-y-6">
      {/* Header + Period Controls */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Household expenses are kept separate from investments and internal transfers.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="grid grid-cols-2 rounded-xl bg-muted p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setScope("month")}
              className={`rounded-lg px-3 py-1.5 transition ${
                scope === "month"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Month
            </button>
            <button
              type="button"
              onClick={() => setScope("year")}
              className={`rounded-lg px-3 py-1.5 transition ${
                scope === "year"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Year
            </button>
          </div>

          <div className="flex items-center gap-1 rounded-xl border bg-card p-1 shadow-sm">
            <button
              type="button"
              aria-label="Previous period"
              onClick={() => shiftPeriod(-1)}
              className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-muted"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={resetToToday}
              className="min-w-[126px] px-2 text-center text-sm font-semibold"
              title="Jump to current period"
            >
              {data?.period.label ?? `${month}/${year}`}
            </button>
            <button
              type="button"
              aria-label="Next period"
              onClick={() => shiftPeriod(1)}
              className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-muted"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {isError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-2xl border border-red-500/30 bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
        >
          <span>{(error as Error)?.message ?? "Failed to load dashboard."}</span>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-400/40 px-2.5 py-1 text-xs font-semibold"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-muted-foreground">
              {scope === "month" ? "Monthly Income" : "Yearly Income"}
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <ArrowDownLeft className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold tracking-tight tabular-nums">
            {isLoading ? "…" : formatInrFromPaise(kpis?.income_paise ?? 0)}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">Salary &amp; other inflows</p>
        </div>

        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-muted-foreground">
              {scope === "month" ? "Monthly Expenses" : "Yearly Expenses"}
            </span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-500/10 text-rose-600 dark:text-rose-400">
              <ArrowUpRight className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold tracking-tight tabular-nums">
            {isLoading ? "…" : formatInrFromPaise(kpis?.expense_paise ?? 0)}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {(kpis?.refund_reimbursement_paise ?? 0) > 0
              ? `Net after ${formatInrFromPaise(kpis!.refund_reimbursement_paise)} refunds`
              : "Household spending only"}
          </p>
        </div>

        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-muted-foreground">Remaining Balance</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/10 text-sky-600 dark:text-sky-400">
              <Wallet className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold tracking-tight tabular-nums">
            {isLoading ? "…" : formatInrFromPaise(kpis?.remaining_balance_paise ?? 0)}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Income − expenses − investments
          </p>
        </div>

        <div className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-muted-foreground">Total Savings</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <PiggyBank className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 text-2xl font-bold tracking-tight tabular-nums">
            {isLoading ? "…" : formatInrFromPaise(kpis?.total_savings_paise ?? 0)}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">Liquid bank, cash &amp; UPI</p>
        </div>
      </div>

      {/* Secondary KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border bg-card p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <CalendarDays className="h-3.5 w-3.5" />
            Today&apos;s Expenses
          </div>
          <div className="mt-1.5 text-lg font-bold tabular-nums">
            {isLoading ? "…" : formatInrFromPaise(kpis?.today_expense_paise ?? 0)}
          </div>
        </div>

        <div className="rounded-2xl border bg-card p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <TrendingUp className="h-3.5 w-3.5 text-indigo-500" />
            Invested ({scope === "month" ? "Month" : "Year"})
          </div>
          <div className="mt-1.5 text-lg font-bold tabular-nums text-indigo-600 dark:text-indigo-400">
            {isLoading ? "…" : formatInrFromPaise(kpis?.investment_amount_paise ?? 0)}
          </div>
        </div>

        <div className="rounded-2xl border bg-card p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <PiggyBank className="h-3.5 w-3.5 text-emerald-500" />
            Savings Rate
          </div>
          <div className="mt-1.5 text-lg font-bold tabular-nums">
            {isLoading ? "…" : `${kpis?.savings_rate_pct ?? 0}%`}
          </div>
          {(kpis?.transfer_amount_paise ?? 0) > 0 && (
            <div className="mt-0.5 flex items-center gap-1 text-[11px] text-muted-foreground">
              <ArrowLeftRight className="h-3 w-3" />
              {formatInrFromPaise(kpis!.transfer_amount_paise)} transferred
            </div>
          )}
        </div>

        <div className="rounded-2xl border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
            <span>Budget Utilization</span>
            {budget?.has_budget && (
              <span
                className={`font-semibold ${
                  budget.status === "exceeded"
                    ? "text-rose-600 dark:text-rose-400"
                    : budget.status === "warning"
                      ? "text-amber-600 dark:text-amber-400"
                      : "text-emerald-600 dark:text-emerald-400"
                }`}
              >
                {budget.utilization_pct}%
              </span>
            )}
          </div>
          {budget?.has_budget ? (
            <>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className={`h-full rounded-full transition-all ${
                    budget.status === "exceeded"
                      ? "bg-rose-500"
                      : budget.status === "warning"
                        ? "bg-amber-500"
                        : "bg-emerald-500"
                  }`}
                  style={{ width: `${Math.min(100, budget.utilization_pct)}%` }}
                />
              </div>
              <div className="mt-1.5 flex items-center justify-between text-[11px] text-muted-foreground">
                <span>{formatInrCompact(budget.spent_paise)} spent</span>
                <span>of {formatInrCompact(budget.limit_paise)}</span>
              </div>
            </>
          ) : (
            <div className="mt-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
              <AlertTriangle className="h-3.5 w-3.5" />
              <span>No overall budget set</span>
            </div>
          )}
        </div>
      </div>

      {/* Charts Row: Income vs Expense + Spending Trend */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold">Income vs Expenses</h2>
              <p className="text-xs text-muted-foreground">
                {scope === "month" ? "Last 6 months cash flow" : `Monthly overview (${year})`}
              </p>
            </div>
            {isFetching && (
              <RefreshCw className="h-3.5 w-3.5 animate-spin text-muted-foreground" />
            )}
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={(data?.income_vs_expense ?? []).map((p) => ({
                  ...p,
                  income: p.income_paise / 100,
                  expense: p.expense_paise / 100,
                  investment: p.investment_paise / 100,
                }))}
                margin={{ top: 4, right: 8, left: -12, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v) => formatInrCompact(Number(v) * 100)}
                />
                <Tooltip
                  formatter={formatTooltipInr}
                  contentStyle={{
                    borderRadius: 12,
                    border: "1px solid hsl(var(--border))",
                    backgroundColor: "hsl(var(--card))",
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="income" name="Income" fill="#10b981" radius={[6, 6, 0, 0]} />
                <Bar dataKey="expense" name="Expenses" fill="#f43f5e" radius={[6, 6, 0, 0]} />
                <Bar dataKey="investment" name="Investments" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="mb-4">
            <h2 className="text-base font-semibold">
              {scope === "month" ? "Daily Spending Trend" : "Monthly Spending Trend"}
            </h2>
            <p className="text-xs text-muted-foreground">
              Net household consumption (excluding transfers &amp; investments)
            </p>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={(data?.spending_trend ?? []).map((p) => ({
                  ...p,
                  expense: p.expense_paise / 100,
                }))}
                margin={{ top: 4, right: 8, left: -12, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="expenseFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.32} />
                    <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.18} />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                <YAxis
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v) => formatInrCompact(Number(v) * 100)}
                />
                <Tooltip
                  formatter={formatTooltipInr}
                  contentStyle={{
                    borderRadius: 12,
                    border: "1px solid hsl(var(--border))",
                    backgroundColor: "hsl(var(--card))",
                    fontSize: 12,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="expense"
                  name="Expenses"
                  stroke="#f43f5e"
                  strokeWidth={2}
                  fill="url(#expenseFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Category Breakdown + Accounts + Investment Summary */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Category Breakdown */}
        <section className="rounded-2xl border bg-card p-5 shadow-sm">
          <h2 className="text-base font-semibold">Expense Breakdown</h2>
          <p className="text-xs text-muted-foreground">By category ({data?.period.label})</p>
          {(data?.expense_breakdown.length ?? 0) === 0 ? (
            <div className="flex h-52 items-center justify-center text-sm text-muted-foreground">
              No household expenses recorded yet.
            </div>
          ) : (
            <div className="mt-3 space-y-4">
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data!.expense_breakdown.map((s) => ({
                        ...s,
                        value: s.amount_paise / 100,
                      }))}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={48}
                      outerRadius={72}
                      paddingAngle={2}
                    >
                      {data!.expense_breakdown.map((entry) => (
                        <Cell key={entry.category_id ?? entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={formatTooltipInr}
                      contentStyle={{
                        borderRadius: 12,
                        border: "1px solid hsl(var(--border))",
                        backgroundColor: "hsl(var(--card))",
                        fontSize: 12,
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-2">
                {data!.expense_breakdown.slice(0, 6).map((cat) => (
                  <div
                    key={cat.category_id ?? cat.name}
                    className="flex items-center justify-between text-xs"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: cat.color }}
                      />
                      <span className="truncate font-medium">
                        {cat.name}
                        {cat.is_archived ? " (Archived)" : ""}
                      </span>
                    </div>
                    <div className="shrink-0 tabular-nums text-muted-foreground">
                      <span className="font-semibold text-foreground">
                        {formatInrFromPaise(cat.amount_paise)}
                      </span>{" "}
                      ({cat.percentage}%)
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* Account Balances */}
        <section className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold">Account Balances</h2>
              <p className="text-xs text-muted-foreground">Active accounts &amp; credit cards</p>
            </div>
            <Link
              to="/accounts"
              className="text-xs font-semibold text-primary hover:underline"
            >
              Manage
            </Link>
          </div>
          {(data?.accounts.length ?? 0) === 0 ? (
            <div className="flex h-52 flex-col items-center justify-center gap-2 text-center text-sm text-muted-foreground">
              <Wallet className="h-7 w-7 opacity-40" />
              <p>No accounts added yet. Add bank, cash, UPI, or credit card accounts in Phase 6.</p>
            </div>
          ) : (
            <div className="mt-4 divide-y">
              {data!.accounts.map((acc) => (
                <div key={acc.id} className="flex items-center justify-between py-2.5 text-sm">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white"
                      style={{ backgroundColor: acc.color }}
                    >
                      {acc.is_liability ? (
                        <CreditCard className="h-4 w-4" />
                      ) : (
                        <Wallet className="h-4 w-4" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <div className="truncate font-medium">{acc.name}</div>
                      <div className="text-[11px] capitalize text-muted-foreground">
                        {acc.is_liability ? "Credit card outstanding" : acc.account_type.replace("_", " ")}
                      </div>
                    </div>
                  </div>
                  <div
                    className={`shrink-0 font-semibold tabular-nums ${
                      acc.is_liability && acc.balance_paise > 0
                        ? "text-rose-600 dark:text-rose-400"
                        : ""
                    }`}
                  >
                    {formatInrFromPaise(acc.balance_paise)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Investment Summary */}
        <section className="rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold">Investment Summary</h2>
              <p className="text-xs text-muted-foreground">Manual offline valuation</p>
            </div>
            <Link
              to="/investments"
              className="text-xs font-semibold text-primary hover:underline"
            >
              View all
            </Link>
          </div>
          <div className="mt-4 space-y-3 rounded-xl bg-muted/40 p-4">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Total Invested</span>
              <span className="font-semibold tabular-nums">
                {formatInrFromPaise(inv?.total_invested_paise ?? 0)}
              </span>
            </div>
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Current Valuation</span>
              <span className="font-semibold tabular-nums">
                {formatInrFromPaise(inv?.current_value_paise ?? 0)}
              </span>
            </div>
            <div className="flex items-center justify-between border-t pt-3 text-sm">
              <span className="text-muted-foreground">Unrealized P&amp;L</span>
              {inv?.unrealized_gain_paise !== null && inv?.unrealized_gain_paise !== undefined ? (
                <span
                  className={`font-bold tabular-nums ${
                    inv.unrealized_gain_paise >= 0
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-rose-600 dark:text-rose-400"
                  }`}
                >
                  {inv.unrealized_gain_paise >= 0 ? "+" : ""}
                  {formatInrFromPaise(inv.unrealized_gain_paise)} ({inv.unrealized_gain_pct}%)
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">No manual valuation yet</span>
              )}
            </div>
          </div>
          <p className="mt-3 text-[11px] text-muted-foreground">
            {inv?.holdings_count ?? 0} active holding(s). Prices are updated manually — no
            external market APIs are called.
          </p>
        </section>
      </div>

      {/* Recent Transactions */}
      <section className="rounded-2xl border bg-card p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold">Recent Transactions</h2>
            <p className="text-xs text-muted-foreground">
              Latest activity in {data?.period.label ?? "this period"}
            </p>
          </div>
          <Link
            to="/transactions"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-primary px-3 text-xs font-semibold text-primary-foreground shadow-sm hover:opacity-95"
          >
            <Plus className="h-3.5 w-3.5" />
            Add
          </Link>
        </div>

        {(data?.recent_transactions.length ?? 0) === 0 ? (
          <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
            No transactions recorded for this period yet.
          </div>
        ) : (
          <div className="divide-y">
            {data!.recent_transactions.map((tx) => {
              const meta = TX_TYPE_META[tx.transaction_type] ?? TX_TYPE_META.expense;
              return (
                <div
                  key={tx.id}
                  className="flex items-center justify-between gap-3 py-3 text-sm"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-medium">{tx.description}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${meta.badgeClass}`}
                      >
                        {txBadgeLabel(tx)}
                      </span>
                    </div>
                    <div className="mt-0.5 truncate text-xs text-muted-foreground">
                      {tx.tx_date} · {tx.category_name ? `${tx.category_name} · ` : ""}
                      {tx.to_account_name
                        ? `${tx.account_name} → ${tx.to_account_name}`
                        : tx.account_name}
                    </div>
                  </div>
                  <div className={`shrink-0 font-semibold tabular-nums ${meta.colorClass}`}>
                    {meta.sign}
                    {formatInrFromPaise(tx.amount_paise)}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
