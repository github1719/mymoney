import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { X, Plus, Trash2, Sparkles, Split, Mic, Square, Loader2 } from "lucide-react";
import { ApiError, apiRequest } from "@/services/api";
import { invalidateFinanceQueries, PAYMENT_METHODS, todayIsoDate } from "@/lib/query";
import type {
  Account,
  Category,
  PaymentMethod,
  QuickSuggestResponse,
  Transaction,
  TxType,
} from "@/types/finance";

interface VoiceParseResult {
  transcript: string;
  transaction_type: TxType;
  amount: string | null;
  description: string;
  tx_date: string;
  payment_method: PaymentMethod | null;
  category_id: string | null;
  category_name: string | null;
  account_id: string | null;
}

interface QuickTransactionModalProps {
  open: boolean;
  onClose: () => void;
  editingTx?: Transaction | null;
  defaultType?: TxType;
}

const TX_TABS: { value: TxType; label: string }[] = [
  { value: "expense", label: "Expense" },
  { value: "income", label: "Income" },
  { value: "investment", label: "Investment" },
  { value: "transfer", label: "Transfer" },
  { value: "refund", label: "Refund" },
  { value: "reimbursement", label: "Reimburse" },
];

export function QuickTransactionModal({
  open,
  onClose,
  editingTx = null,
  defaultType = "expense",
}: QuickTransactionModalProps) {
  const qc = useQueryClient();
  const [txType, setTxType] = useState<TxType>(defaultType);
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [txDate, setTxDate] = useState(todayIsoDate());
  const [accountId, setAccountId] = useState("");
  const [toAccountId, setToAccountId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("upi");
  const [notes, setNotes] = useState("");
  const [useSplits, setUseSplits] = useState(false);
  const [splits, setSplits] = useState<{ category_id: string; amount: string }[]>([]);
  const [suggestedNote, setSuggestedNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Local offline voice entry state (faster-whisper backend — zero cloud audio)
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceTranscript, setVoiceTranscript] = useState<string | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const speechRecRef = useRef<any>(null);

  const stopTracks = () => {
    mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
    mediaStreamRef.current = null;
  };

  useEffect(() => {
    if (!open) {
      if (mediaRecorderRef.current?.state === "recording") {
        mediaRecorderRef.current.stop();
      }
      try {
        speechRecRef.current?.stop?.();
      } catch {
        // ignore
      }
      stopTracks();
      setRecording(false);
      setTranscribing(false);
      setVoiceTranscript(null);
    }
  }, [open]);

  const applyVoiceResult = (res: VoiceParseResult) => {
    setVoiceTranscript(res.transcript);
    setTxType(res.transaction_type);
    if (res.amount) setAmount(res.amount);
    if (res.description) setDescription(res.description);
    if (res.tx_date) setTxDate(res.tx_date);
    if (res.payment_method) setPaymentMethod(res.payment_method);
    if (res.account_id) setAccountId(res.account_id);
    if (res.category_id && res.transaction_type !== "transfer") {
      setCategoryId(res.category_id);
      setSuggestedNote(`Voice matched → ${res.category_name}`);
    }
  };

  const handleBrowserSpeechFallback = () => {
    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setError(
        "Voice recognition is unavailable on this browser. Tap the Description field and use your keyboard mic instead.",
      );
      return;
    }

    if (recording && speechRecRef.current) {
      speechRecRef.current.stop();
      return;
    }

    const rec = new SpeechRec();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    speechRecRef.current = rec;

    rec.onresult = (event: any) => {
      const transcript = event?.results?.[0]?.[0]?.transcript?.trim() ?? "";
      setRecording(false);
      if (!transcript) {
        setError("Could not hear any speech. Please try again.");
        return;
      }
      setTranscribing(true);
      void apiRequest<VoiceParseResult>("/api/v1/voice/parse-text", {
        method: "POST",
        body: JSON.stringify({ transcript }),
      })
        .then((res) => applyVoiceResult(res))
        .catch((err) => {
          setError(err instanceof ApiError ? err.message : "Could not parse voice input.");
        })
        .finally(() => setTranscribing(false));
    };

    rec.onerror = (ev: any) => {
      setRecording(false);
      setTranscribing(false);
      if (ev?.error === "not-allowed" || ev?.error === "service-not-allowed") {
        setError("Microphone permission denied. Allow mic access in Safari settings.");
      } else {
        setError(`Voice input failed (${ev?.error ?? "unknown"}). Try again or type manually.`);
      }
    };

    rec.onend = () => {
      setRecording(false);
    };

    try {
      setVoiceTranscript(null);
      setRecording(true);
      rec.start();
    } catch {
      setRecording(false);
      setError("Could not start browser speech recognition.");
    }
  };

  const handleToggleVoice = async () => {
    setError(null);

    // On cloud (Render Free tier), backend Whisper is disabled to stay under 512 MB RAM;
    // automatically use browser SpeechRecognition + backend /voice/parse-text.
    if (voiceStatus && !voiceStatus.enabled) {
      handleBrowserSpeechFallback();
      return;
    }

    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      return;
    }

    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(
        "Microphone unavailable in this browser context. On iPhone, use Tailscale HTTPS (plain HTTP LAN blocks mic access) or your iOS keyboard mic.",
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const preferredTypes = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
      const mimeType = preferredTypes.find((t) => MediaRecorder.isTypeSupported(t)) ?? "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      audioChunksRef.current = [];
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        stopTracks();
        setRecording(false);
        const blobType = recorder.mimeType || mimeType || "audio/webm";
        const ext = blobType.includes("mp4") ? "m4a" : blobType.includes("ogg") ? "ogg" : "webm";
        const blob = new Blob(audioChunksRef.current, { type: blobType });
        if (blob.size < 200) {
          setError("Recording was too short. Please try again.");
          return;
        }
        const fd = new FormData();
        fd.append("file", blob, `voice.${ext}`);
        setTranscribing(true);
        void apiRequest<VoiceParseResult>("/api/v1/voice/transcribe", {
          method: "POST",
          body: fd,
        })
          .then((res) => applyVoiceResult(res))
          .catch((err) => {
            setError(err instanceof ApiError ? err.message : "Could not transcribe voice clip.");
          })
          .finally(() => setTranscribing(false));
      };

      recorder.start();
      setRecording(true);
      setVoiceTranscript(null);
    } catch {
      stopTracks();
      setError(
        "Microphone permission denied or blocked. Allow mic access or open via localhost / HTTPS.",
      );
    }
  };

  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/api/v1/accounts"),
    enabled: open,
  });

  const { data: voiceStatus } = useQuery({
    queryKey: ["voice-status"],
    queryFn: () =>
      apiRequest<{ enabled: boolean; engine: string }>("/api/v1/voice/status"),
    enabled: open,
    staleTime: 60_000,
  });

  const { data: allCategories = [] } = useQuery({
    queryKey: ["categories", "active"],
    queryFn: () => apiRequest<Category[]>("/api/v1/categories?include_inactive=false"),
    enabled: open,
  });

  const groupForType =
    txType === "income" ? "income" : txType === "investment" ? "investment" : "expense";
  const filteredCategories = allCategories.filter((c) => c.group_type === groupForType);

  // Initialize form state when modal opens
  useEffect(() => {
    if (!open) return;
    setError(null);
    setSuggestedNote(null);
    if (editingTx) {
      setTxType(editingTx.transaction_type);
      setAmount(editingTx.amount_str);
      setDescription(editingTx.description);
      setTxDate(editingTx.tx_date);
      setAccountId(editingTx.account_id);
      setToAccountId(editingTx.to_account_id ?? "");
      setCategoryId(editingTx.category_id ?? "");
      setPaymentMethod(editingTx.payment_method);
      setNotes(editingTx.notes ?? "");
      if (editingTx.is_split && editingTx.splits.length >= 2) {
        setUseSplits(true);
        setSplits(
          editingTx.splits.map((s) => ({
            category_id: s.category_id,
            amount: (s.amount_paise / 100).toFixed(2),
          })),
        );
      } else {
        setUseSplits(false);
        setSplits([]);
      }
    } else {
      setTxType(defaultType);
      setAmount("");
      setDescription("");
      setTxDate(todayIsoDate());
      setToAccountId("");
      setCategoryId("");
      setNotes("");
      setUseSplits(false);
      setSplits([]);
      void apiRequest<QuickSuggestResponse>("/api/v1/transactions/quick-suggest", {
        method: "POST",
        body: JSON.stringify({ description: "", transaction_type: defaultType }),
      })
        .then((s) => {
          if (s.last_used_account_id) setAccountId(s.last_used_account_id);
          if (s.last_used_payment_method) setPaymentMethod(s.last_used_payment_method);
        })
        .catch(() => {});
    }
  }, [open, editingTx, defaultType]);

  // Default to first available account if none selected
  useEffect(() => {
    if (open && !accountId && accounts.length > 0) {
      setAccountId(accounts[0].id);
    }
  }, [open, accountId, accounts]);

  // Offline alias keyword auto-suggestion on description input
  useEffect(() => {
    if (!open || editingTx || txType === "transfer" || useSplits || description.trim().length < 2) {
      return;
    }
    const timer = window.setTimeout(() => {
      void apiRequest<QuickSuggestResponse>("/api/v1/transactions/quick-suggest", {
        method: "POST",
        body: JSON.stringify({ description, transaction_type: txType }),
      })
        .then((s) => {
          if (s.suggested_category_id) {
            setCategoryId(s.suggested_category_id);
            setSuggestedNote(`Matched "${s.matched_alias}" → ${s.suggested_category_name}`);
          } else {
            setSuggestedNote(null);
          }
        })
        .catch(() => {});
    }, 250);
    return () => window.clearTimeout(timer);
  }, [open, editingTx, description, txType, useSplits]);

  if (!open) return null;

  const handleToggleSplits = () => {
    if (!useSplits) {
      setUseSplits(true);
      const first = filteredCategories[0]?.id ?? "";
      const second = filteredCategories[1]?.id ?? first;
      setSplits([
        { category_id: categoryId || first, amount: "" },
        { category_id: second, amount: "" },
      ]);
    } else {
      setUseSplits(false);
      setSplits([]);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!accountId) {
      setError("Please add an account first (Settings → Accounts & Cards).");
      return;
    }
    if (!amount || Number(amount) <= 0) {
      setError("Enter an amount greater than zero.");
      return;
    }
    if (txType === "transfer" && (!toAccountId || toAccountId === accountId)) {
      setError("Select a different destination account for the transfer.");
      return;
    }

    const body: Record<string, unknown> = {
      transaction_type: txType,
      amount: amount.trim(),
      tx_date: txDate,
      description: description.trim() || `${txType.charAt(0).toUpperCase()}${txType.slice(1)}`,
      notes: notes.trim() || null,
      payment_method: paymentMethod,
      account_id: accountId,
      to_account_id: txType === "transfer" ? toAccountId : null,
      category_id: txType !== "transfer" && !useSplits ? categoryId || null : null,
      splits: useSplits && txType !== "transfer" ? splits : [],
    };

    setSaving(true);
    try {
      if (editingTx) {
        await apiRequest(`/api/v1/transactions/${editingTx.id}`, {
          method: "PUT",
          body: JSON.stringify(body),
        });
      } else {
        await apiRequest("/api/v1/transactions", {
          method: "POST",
          body: JSON.stringify(body),
        });
      }
      invalidateFinanceQueries(qc);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save transaction.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 backdrop-blur-sm sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label={editingTx ? "Edit transaction" : "Add transaction"}
    >
      <div className="max-h-[92vh] w-full overflow-y-auto rounded-t-3xl border bg-card p-5 shadow-xl sm:max-w-lg sm:rounded-2xl sm:p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-bold tracking-tight">
            {editingTx ? "Edit Transaction" : "Quick Add Transaction"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="flex h-9 w-9 items-center justify-center rounded-xl text-muted-foreground hover:bg-muted"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Offline Local Voice Entry */}
        {!editingTx && (
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-muted/40 px-3 py-2">
            <div className="min-w-0 text-xs text-muted-foreground">
              {recording ? (
                <span className="font-semibold text-rose-600 dark:text-rose-400">
                  Listening locally… tap Stop when done
                </span>
              ) : transcribing ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-primary">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Transcribing offline on laptop…
                </span>
              ) : voiceTranscript ? (
                <span className="truncate">
                  Heard: <strong>&ldquo;{voiceTranscript}&rdquo;</strong> — review &amp; save
                </span>
              ) : (
                <span>
                  Voice entry ({voiceStatus?.enabled ? "local Whisper" : "browser speech"}):{" "}
                  <em>&ldquo;Spent 300 on milk&rdquo;</em>
                </span>
              )}
            </div>
            <button
              type="button"
              disabled={transcribing}
              onClick={() => void handleToggleVoice()}
              className={`inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition disabled:opacity-50 ${
                recording
                  ? "bg-rose-600 text-white"
                  : "border bg-card text-foreground hover:bg-muted"
              }`}
            >
              {recording ? (
                <>
                  <Square className="h-3 w-3 fill-current" />
                  Stop
                </>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5 text-primary" />
                  Speak
                </>
              )}
            </button>
          </div>
        )}

        {/* Type selector pills */}
        <div className="mb-4 flex flex-wrap gap-1.5">
          {TX_TABS.map((t) => (
            <button
              key={t.value}
              type="button"
              onClick={() => {
                setTxType(t.value);
                setCategoryId("");
                setSuggestedNote(null);
              }}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                txType === t.value
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "bg-muted text-muted-foreground hover:text-foreground"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-xl border border-red-500/30 bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Amount (₹)</label>
              <input
                type="text"
                inputMode="decimal"
                placeholder="300"
                value={amount}
                onChange={(e) => setAmount(e.target.value.replace(/[^0-9.]/g, ""))}
                autoFocus
                className="h-12 w-full rounded-xl border bg-background px-3.5 text-lg font-bold tabular-nums outline-none ring-ring focus:ring-2"
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Date</label>
              <input
                type="date"
                value={txDate}
                onChange={(e) => setTxDate(e.target.value)}
                className="h-12 w-full rounded-xl border bg-background px-3 text-sm outline-none ring-ring focus:ring-2"
                required
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Description</label>
            <input
              type="text"
              placeholder="e.g., Milk, Petrol, Electricity bill, SIP contribution"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              required
            />
            {suggestedNote && (
              <p className="flex items-center gap-1 text-[11px] font-medium text-primary">
                <Sparkles className="h-3 w-3" />
                {suggestedNote}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">
                {txType === "transfer" ? "From Account" : "Account"}
              </label>
              {accounts.length === 0 ? (
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const created = await apiRequest<Account>("/api/v1/accounts", {
                        method: "POST",
                        body: JSON.stringify({
                          name: "Cash",
                          account_type: "cash",
                          opening_balance: "0",
                          color: "#10b981",
                        }),
                      });
                      invalidateFinanceQueries(qc);
                      setAccountId(created.id);
                    } catch (err) {
                      setError(err instanceof ApiError ? err.message : "Could not create account.");
                    }
                  }}
                  className="flex h-11 w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-primary/50 bg-primary/5 px-3 text-xs font-semibold text-primary hover:bg-primary/10"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Quick-add Cash account
                </button>
              ) : (
                <select
                  value={accountId}
                  onChange={(e) => setAccountId(e.target.value)}
                  className="h-11 w-full rounded-xl border bg-background px-3 text-sm outline-none ring-ring focus:ring-2"
                  required
                >
                  <option value="">Select account…</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({a.account_type.replace("_", " ")})
                    </option>
                  ))}
                </select>
              )}
            </div>

            {txType === "transfer" ? (
              <div className="space-y-1">
                <label className="text-xs font-medium text-muted-foreground">To Account</label>
                <select
                  value={toAccountId}
                  onChange={(e) => setToAccountId(e.target.value)}
                  className="h-11 w-full rounded-xl border bg-background px-3 text-sm outline-none ring-ring focus:ring-2"
                  required
                >
                  <option value="">Select destination…</option>
                  {accounts
                    .filter((a) => a.id !== accountId)
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} {a.is_liability ? "(Pay CC bill)" : ""}
                      </option>
                    ))}
                </select>
              </div>
            ) : (
              <div className="space-y-1">
                <label className="text-xs font-medium text-muted-foreground">Payment Method</label>
                <select
                  value={paymentMethod}
                  onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                  className="h-11 w-full rounded-xl border bg-background px-3 text-sm outline-none ring-ring focus:ring-2"
                >
                  {PAYMENT_METHODS.map((pm) => (
                    <option key={pm.value} value={pm.value}>
                      {pm.label}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {txType !== "transfer" && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-medium text-muted-foreground">
                  {useSplits ? "Split Across Categories" : "Category"}
                </label>
                <button
                  type="button"
                  onClick={handleToggleSplits}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                >
                  <Split className="h-3.5 w-3.5" />
                  {useSplits ? "Single category" : "Split"}
                </button>
              </div>

              {!useSplits ? (
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="h-11 w-full rounded-xl border bg-background px-3 text-sm outline-none ring-ring focus:ring-2"
                >
                  <option value="">Select category…</option>
                  {filteredCategories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              ) : (
                <div className="space-y-2 rounded-xl border bg-muted/30 p-3">
                  {splits.map((sp, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <select
                        value={sp.category_id}
                        onChange={(e) => {
                          const next = [...splits];
                          next[idx] = { ...next[idx], category_id: e.target.value };
                          setSplits(next);
                        }}
                        className="h-10 flex-1 rounded-lg border bg-background px-2 text-xs"
                      >
                        {filteredCategories.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        inputMode="decimal"
                        placeholder="₹"
                        value={sp.amount}
                        onChange={(e) => {
                          const next = [...splits];
                          next[idx] = {
                            ...next[idx],
                            amount: e.target.value.replace(/[^0-9.]/g, ""),
                          };
                          setSplits(next);
                        }}
                        className="h-10 w-24 rounded-lg border bg-background px-2 text-xs tabular-nums"
                      />
                      {splits.length > 2 && (
                        <button
                          type="button"
                          onClick={() => setSplits(splits.filter((_, i) => i !== idx))}
                          className="p-1.5 text-muted-foreground hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={() =>
                      setSplits([
                        ...splits,
                        { category_id: filteredCategories[0]?.id ?? "", amount: "" },
                      ])
                    }
                    className="inline-flex items-center gap-1 text-xs font-medium text-primary"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add split line
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Notes (optional)</label>
            <input
              type="text"
              placeholder="Optional note or reference"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="h-10 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="mt-2 h-12 w-full rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition hover:opacity-95 disabled:opacity-60"
          >
            {saving
              ? "Saving…"
              : editingTx
                ? "Save Changes"
                : `Add ${txType.charAt(0).toUpperCase()}${txType.slice(1)}`}
          </button>
        </form>
      </div>
    </div>
  );
}
