import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, CreditCard, Wallet, Archive, ArrowLeftRight, RotateCcw } from "lucide-react";
import { ApiError, apiRequest } from "@/services/api";
import { formatInrFromPaise } from "@/lib/currency";
import { invalidateFinanceQueries, todayIsoDate } from "@/lib/query";
import type { Account, AccountType } from "@/types/finance";

export function AccountsTab() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [type, setType] = useState<AccountType>("savings");
  const [institution, setInstitution] = useState("");
  const [openingBalance, setOpeningBalance] = useState("0");
  const [ccLimit, setCcLimit] = useState("");
  const [dueDay, setDueDay] = useState("");
  const [color, setColor] = useState("#0ea5e9");
  const [error, setError] = useState<string | null>(null);

  // Quick transfer / CC bill payment
  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [trAmount, setTrAmount] = useState("");
  const [trMsg, setTrMsg] = useState<string | null>(null);

  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts", "all"],
    queryFn: () => apiRequest<Account[]>("/api/v1/accounts?include_archived=true"),
  });

  const activeAccounts = accounts.filter((a) => !a.is_archived);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/accounts", {
        method: "POST",
        body: JSON.stringify({
          name,
          account_type: type,
          institution: institution || null,
          opening_balance: openingBalance || "0",
          color,
          credit_card:
            type === "credit_card"
              ? {
                  credit_limit: ccLimit || "0",
                  due_day: dueDay ? Number(dueDay) : null,
                }
              : null,
        }),
      });
      setName("");
      setInstitution("");
      setOpeningBalance("0");
      setCcLimit("");
      setDueDay("");
      invalidateFinanceQueries(qc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create account.");
    }
  };

  const handleTransfer = async (e: FormEvent) => {
    e.preventDefault();
    setTrMsg(null);
    setError(null);
    const src = fromId || activeAccounts[0]?.id;
    const dst = toId || activeAccounts.find((a) => a.id !== src)?.id;
    if (!src || !dst || src === dst) {
      setError("Pick two different accounts for the transfer.");
      return;
    }
    try {
      const dstObj = activeAccounts.find((a) => a.id === dst);
      await apiRequest("/api/v1/accounts/transfer", {
        method: "POST",
        body: JSON.stringify({
          from_account_id: src,
          to_account_id: dst,
          amount: trAmount,
          tx_date: todayIsoDate(),
          description: dstObj?.is_liability ? `CC Payment: ${dstObj.name}` : "Account transfer",
          is_cc_payment: Boolean(dstObj?.is_liability),
        }),
      });
      setTrAmount("");
      setTrMsg("Transfer recorded without affecting income or household expenses.");
      invalidateFinanceQueries(qc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Transfer failed.");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      )}
      {trMsg && (
        <div className="rounded-xl bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
          {trMsg}
        </div>
      )}

      <form onSubmit={handleCreate} className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
        <h2 className="text-base font-semibold">Add Account or Credit Card</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <input required placeholder="Account name (e.g., HDFC Savings)" value={name} onChange={(e) => setName(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
          <select value={type} onChange={(e) => setType(e.target.value as AccountType)} className="h-10 rounded-xl border bg-background px-3 text-sm">
            <option value="savings">Savings Bank</option>
            <option value="bank">Other Bank</option>
            <option value="cash">Cash</option>
            <option value="upi">UPI Wallet</option>
            <option value="credit_card">Credit Card</option>
            <option value="other">Other</option>
          </select>
          <input placeholder="Bank / Institution (optional)" value={institution} onChange={(e) => setInstitution(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
          <input inputMode="decimal" placeholder={type === "credit_card" ? "Opening outstanding (₹)" : "Opening balance (₹)"} value={openingBalance} onChange={(e) => setOpeningBalance(e.target.value.replace(/[^0-9.-]/g, ""))} className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums" />
          {type === "credit_card" && (
            <>
              <input inputMode="decimal" placeholder="Credit limit (₹)" value={ccLimit} onChange={(e) => setCcLimit(e.target.value.replace(/[^0-9.]/g, ""))} className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums" />
              <input inputMode="numeric" placeholder="Due day (1-31)" value={dueDay} onChange={(e) => setDueDay(e.target.value.replace(/\D/g, ""))} className="h-10 rounded-xl border bg-background px-3 text-sm" />
            </>
          )}
          <div className="flex items-center gap-2">
            <input type="color" aria-label="Account color" value={color} onChange={(e) => setColor(e.target.value)} className="h-10 w-12 cursor-pointer rounded-lg border bg-background p-1" />
            <button type="submit" className="inline-flex h-10 flex-1 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
              <Plus className="h-4 w-4" /> Add Account
            </button>
          </div>
        </div>
      </form>

      {activeAccounts.length >= 2 && (
        <form onSubmit={handleTransfer} className="space-y-3 rounded-2xl border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-2">
            <ArrowLeftRight className="h-4 w-4 text-primary" />
            <h2 className="text-base font-semibold">Transfer or Credit Card Bill Payment</h2>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-4">
            <select value={fromId || activeAccounts[0]?.id || ""} onChange={(e) => setFromId(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              {activeAccounts.map((a) => <option key={a.id} value={a.id}>From: {a.name}</option>)}
            </select>
            <select value={toId || activeAccounts[1]?.id || ""} onChange={(e) => setToId(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm">
              {activeAccounts.map((a) => <option key={a.id} value={a.id}>To: {a.name} {a.is_liability ? "(CC Bill)" : ""}</option>)}
            </select>
            <input required inputMode="decimal" placeholder="Amount (₹)" value={trAmount} onChange={(e) => setTrAmount(e.target.value.replace(/[^0-9.]/g, ""))} className="h-10 rounded-xl border bg-background px-3 text-sm tabular-nums" />
            <button type="submit" className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">Record Transfer</button>
          </div>
        </form>
      )}

      <section className="rounded-2xl border bg-card p-5 shadow-sm">
        <h2 className="mb-3 text-base font-semibold">Your Accounts ({accounts.length})</h2>
        {accounts.length === 0 ? (
          <p className="text-sm text-muted-foreground">No accounts yet. Add Cash, Bank, UPI, or Credit Cards above.</p>
        ) : (
          <div className="divide-y">
            {accounts.map((acc) => (
              <div key={acc.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl text-white" style={{ backgroundColor: acc.color }}>
                    {acc.is_liability ? <CreditCard className="h-4 w-4" /> : <Wallet className="h-4 w-4" />}
                  </div>
                  <div>
                    <div className="font-semibold">
                      {acc.name}
                      {acc.is_archived && <span className="ml-2 rounded-full bg-muted px-2 py-0.5 text-[10px]">Archived</span>}
                    </div>
                    <div className="text-xs capitalize text-muted-foreground">
                      {acc.account_type.replace("_", " ")}
                      {acc.institution ? ` · ${acc.institution}` : ""}
                      {acc.credit_card?.credit_limit_paise
                        ? ` · Limit ${formatInrFromPaise(acc.credit_card.credit_limit_paise)}`
                        : ""}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="text-right">
                    <div className={`font-bold tabular-nums ${acc.is_liability && acc.current_balance_paise > 0 ? "text-rose-600 dark:text-rose-400" : ""}`}>
                      {formatInrFromPaise(acc.current_balance_paise)}
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {acc.is_liability ? "Outstanding" : "Current balance"}
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label={acc.is_archived ? "Restore account" : "Archive account"}
                    onClick={async () => {
                      await apiRequest(`/api/v1/accounts/${acc.id}/${acc.is_archived ? "restore" : "archive"}`, { method: "POST" });
                      invalidateFinanceQueries(qc);
                    }}
                    className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
                  >
                    {acc.is_archived ? <RotateCcw className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
