import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Pencil, Trash2, ArrowLeftRight } from "lucide-react";
import { apiRequest } from "@/services/api";
import { formatInrFromPaise } from "@/lib/currency";
import { invalidateFinanceQueries } from "@/lib/query";
import { QuickTransactionModal } from "@/features/transactions/QuickTransactionModal";
import type {
  Account,
  Category,
  Transaction,
  TransactionListResponse,
} from "@/types/finance";

const BADGE_MAP: Record<string, string> = {
  expense: "bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
  income: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  refund: "bg-teal-100 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300",
  reimbursement: "bg-teal-100 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300",
  investment: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
  transfer: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
};

export function TransactionsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [txType, setTxType] = useState("");
  const [accountId, setAccountId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editingTx, setEditingTx] = useState<Transaction | null>(null);

  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/api/v1/accounts?include_archived=true"),
  });
  const { data: categories = [] } = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/api/v1/categories?include_archived=true"),
  });

  const params = new URLSearchParams({ page_size: "100" });
  if (search.trim()) params.set("search", search.trim());
  if (txType) params.set("transaction_type", txType);
  if (accountId) params.set("account_id", accountId);
  if (categoryId) params.set("category_id", categoryId);
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);

  const { data, isLoading } = useQuery({
    queryKey: ["transactions", params.toString()],
    queryFn: () => apiRequest<TransactionListResponse>(`/api/v1/transactions?${params.toString()}`),
  });

  const handleDelete = async (tx: Transaction) => {
    if (!window.confirm(`Delete "${tx.description}" (${formatInrFromPaise(tx.amount_paise)})?`)) {
      return;
    }
    await apiRequest(`/api/v1/transactions/${tx.id}`, { method: "DELETE" });
    invalidateFinanceQueries(qc);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Transactions</h1>
          <p className="text-sm text-muted-foreground">
            Fast manual entry, splits, refunds, transfers &amp; full history.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingTx(null);
            setModalOpen(true);
          }}
          className="inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm hover:opacity-95"
        >
          <Plus className="h-4 w-4" />
          Add Transaction
        </button>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border bg-card p-3.5">
          <div className="text-xs text-muted-foreground">Income</div>
          <div className="mt-1 text-base font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
            {formatInrFromPaise(data?.summary_income_paise ?? 0)}
          </div>
        </div>
        <div className="rounded-xl border bg-card p-3.5">
          <div className="text-xs text-muted-foreground">Expenses (Net)</div>
          <div className="mt-1 text-base font-bold tabular-nums text-rose-600 dark:text-rose-400">
            {formatInrFromPaise(data?.summary_expense_paise ?? 0)}
          </div>
        </div>
        <div className="rounded-xl border bg-card p-3.5">
          <div className="text-xs text-muted-foreground">Investments</div>
          <div className="mt-1 text-base font-bold tabular-nums text-indigo-600 dark:text-indigo-400">
            {formatInrFromPaise(data?.summary_investment_paise ?? 0)}
          </div>
        </div>
        <div className="rounded-xl border bg-card p-3.5">
          <div className="text-xs text-muted-foreground">Transfers</div>
          <div className="mt-1 text-base font-bold tabular-nums text-muted-foreground">
            {formatInrFromPaise(data?.summary_transfer_paise ?? 0)}
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="grid gap-2.5 rounded-2xl border bg-card p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search description or notes…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-10 w-full rounded-xl border bg-background pl-9 pr-3 text-sm outline-none ring-ring focus:ring-2"
          />
        </div>
        <select
          value={txType}
          onChange={(e) => setTxType(e.target.value)}
          className="h-10 rounded-xl border bg-background px-2.5 text-sm"
        >
          <option value="">All types</option>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
          <option value="investment">Investment</option>
          <option value="transfer">Transfer</option>
          <option value="refund">Refund</option>
          <option value="reimbursement">Reimbursement</option>
        </select>
        <select
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
          className="h-10 rounded-xl border bg-background px-2.5 text-sm"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.group_type})
            </option>
          ))}
        </select>
        <select
          value={accountId}
          onChange={(e) => setAccountId(e.target.value)}
          className="h-10 rounded-xl border bg-background px-2.5 text-sm"
        >
          <option value="">All accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <div className="flex gap-1.5">
          <input
            type="date"
            aria-label="From date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="h-10 min-w-0 flex-1 rounded-xl border bg-background px-2 text-xs"
          />
          <input
            type="date"
            aria-label="To date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="h-10 min-w-0 flex-1 rounded-xl border bg-background px-2 text-xs"
          />
        </div>
      </div>

      {/* Transaction List */}
      <div className="rounded-2xl border bg-card shadow-sm">
        {isLoading ? (
          <div className="p-8 text-center text-sm text-muted-foreground">Loading transactions…</div>
        ) : (data?.items.length ?? 0) === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center text-sm text-muted-foreground">
            <ArrowLeftRight className="mb-3 h-8 w-8 opacity-40" />
            <p>No matching transactions found.</p>
          </div>
        ) : (
          <div className="divide-y">
            {data!.items.map((tx) => (
              <div
                key={tx.id}
                className="flex items-center justify-between gap-3 p-4 hover:bg-muted/30"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-medium">{tx.description}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ${
                        BADGE_MAP[tx.transaction_type] ?? BADGE_MAP.expense
                      }`}
                    >
                      {tx.transfer_subtype === "cc_payment"
                        ? "CC Payment"
                        : tx.transaction_type}
                    </span>
                    {tx.is_split && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                        {tx.splits.length} splits
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 truncate text-xs text-muted-foreground">
                    {tx.tx_date} · {tx.category_name ? `${tx.category_name} · ` : ""}
                    {tx.to_account_name
                      ? `${tx.account_name} → ${tx.to_account_name}`
                      : `${tx.account_name} (${tx.payment_method.replace("_", " ")})`}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span
                    className={`font-semibold tabular-nums ${
                      tx.transaction_type === "expense"
                        ? "text-rose-600 dark:text-rose-400"
                        : tx.transaction_type === "income" ||
                            tx.transaction_type === "refund" ||
                            tx.transaction_type === "reimbursement"
                          ? "text-emerald-600 dark:text-emerald-400"
                          : tx.transaction_type === "investment"
                            ? "text-indigo-600 dark:text-indigo-400"
                            : "text-muted-foreground"
                    }`}
                  >
                    {tx.transaction_type === "expense" ? "-" : tx.transaction_type === "income" ? "+" : ""}
                    {formatInrFromPaise(tx.amount_paise)}
                  </span>
                  <button
                    type="button"
                    aria-label="Edit transaction"
                    onClick={() => {
                      setEditingTx(tx);
                      setModalOpen(true);
                    }}
                    className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    aria-label="Delete transaction"
                    onClick={() => void handleDelete(tx)}
                    className="rounded-lg p-1.5 text-muted-foreground hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <QuickTransactionModal
        open={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setEditingTx(null);
        }}
        editingTx={editingTx}
      />
    </div>
  );
}
