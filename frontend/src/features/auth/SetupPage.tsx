import { useState, type FormEvent } from "react";
import { ShieldCheck, Wallet, Eye, EyeOff, Lock } from "lucide-react";
import { useAuth } from "./AuthContext";
import { ApiError } from "@/services/api";

export function SetupPage() {
  const { setup } = useAuth();
  const [displayName, setDisplayName] = useState("Owner");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pin, setPin] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (username.trim().length < 3) {
      setError("Username must be at least 3 characters.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (pin && !/^\d{4,6}$/.test(pin)) {
      setError("Optional PIN must be 4 to 6 digits.");
      return;
    }

    setSubmitting(true);
    try {
      await setup({
        username: username.trim(),
        display_name: displayName.trim() || "Owner",
        password,
        pin: pin || undefined,
      });
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not complete initial setup.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4 sm:p-6">
      <div className="w-full max-w-md rounded-2xl border bg-card p-6 shadow-sm sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Wallet className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Welcome to MyMoney</h1>
            <p className="text-sm text-muted-foreground">
              Create your local vault password
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/30 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
            >
              {error}
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="displayName" className="text-sm font-medium">
              Your name
            </label>
            <input
              id="displayName"
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              placeholder="e.g., Shahzad"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="setupUsername" className="text-sm font-medium">
              Username
            </label>
            <input
              id="setupUsername"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              placeholder="e.g., shahzad"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="setupPassword" className="text-sm font-medium">
              Password <span className="text-xs text-muted-foreground">(min 8 chars)</span>
            </label>
            <div className="relative">
              <input
                id="setupPassword"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background pl-3.5 pr-11 text-sm outline-none ring-ring focus:ring-2"
                placeholder="Choose a strong password"
                required
              />
              <button
                type="button"
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted-foreground hover:text-foreground"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="confirmPassword" className="text-sm font-medium">
              Confirm password
            </label>
            <input
              id="confirmPassword"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              placeholder="Re-enter password"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="setupPin" className="text-sm font-medium">
              Quick PIN{" "}
              <span className="text-xs text-muted-foreground">(optional, 4–6 digits)</span>
            </label>
            <input
              id="setupPin"
              type="password"
              inputMode="numeric"
              pattern="\d{4,6}"
              maxLength={6}
              value={pin}
              onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
              className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm tracking-widest outline-none ring-ring focus:ring-2"
              placeholder="••••"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition hover:opacity-95 disabled:opacity-60"
          >
            <Lock className="h-4 w-4" />
            {submitting ? "Creating vault…" : "Create Local Account"}
          </button>
        </form>

        <div className="mt-6 flex items-start gap-2.5 rounded-xl bg-muted/50 p-3 text-xs text-muted-foreground">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          <p>
            Stored strictly on your laptop using Argon2id password hashing. No email, no
            cloud sync, no external account required.
          </p>
        </div>
      </div>
    </div>
  );
}
