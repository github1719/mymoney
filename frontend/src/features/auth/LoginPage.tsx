import { useState, type FormEvent } from "react";
import { Wallet, KeyRound, Grid3X3, Eye, EyeOff, ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "./AuthContext";
import { ApiError } from "@/services/api";

function getLastUsername(): string {
  try {
    return window.localStorage.getItem("mymoney_last_username") ?? "";
  } catch {
    return "";
  }
}

export function LoginPage() {
  const { status, login, loginWithPin, register } = useAuth();
  const pinAvailable = Boolean(status?.pin_enabled);
  const allowRegistration = status?.allow_registration !== false;
  const [mode, setMode] = useState<"password" | "pin" | "register">(
    pinAvailable ? "pin" : "password",
  );
  const [username, setUsername] = useState(getLastUsername);
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pin, setPin] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handlePasswordSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login({ username: username.trim(), password });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handlePinSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!/^\d{4,6}$/.test(pin)) {
      setError("Enter your 4 to 6 digit PIN.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await loginWithPin(pin, username);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Incorrect PIN.");
      setPin("");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: FormEvent) => {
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
      await register({
        username: username.trim(),
        display_name: displayName.trim() || username.trim(),
        password,
        pin: pin || undefined,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create account.");
    } finally {
      setSubmitting(false);
    }
  };

  const tabCols = pinAvailable && allowRegistration ? "grid-cols-3" : "grid-cols-2";

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4 sm:p-6">
      <div className="w-full max-w-md rounded-2xl border bg-card p-6 shadow-sm sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Wallet className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">MyMoney</h1>
            <p className="text-sm text-muted-foreground">
              {mode === "register"
                ? "Create your private personal vault"
                : status?.is_remote
                  ? "Remote access — sign in required"
                  : "Sign in to your personal vault"}
            </p>
          </div>
        </div>

        {(pinAvailable || allowRegistration) && (
          <div className={`mb-5 grid ${tabCols} gap-1 rounded-xl bg-muted p-1`}>
            <button
              type="button"
              onClick={() => {
                setMode("password");
                setError(null);
              }}
              className={`flex h-9 items-center justify-center gap-1.5 rounded-lg text-xs font-medium transition sm:text-sm ${
                mode === "password"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <KeyRound className="h-3.5 w-3.5" />
              Sign In
            </button>
            {pinAvailable && (
              <button
                type="button"
                onClick={() => {
                  setMode("pin");
                  setError(null);
                }}
                className={`flex h-9 items-center justify-center gap-1.5 rounded-lg text-xs font-medium transition sm:text-sm ${
                  mode === "pin"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <Grid3X3 className="h-3.5 w-3.5" />
                Quick PIN
              </button>
            )}
            {allowRegistration && (
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError(null);
                }}
                className={`flex h-9 items-center justify-center gap-1.5 rounded-lg text-xs font-medium transition sm:text-sm ${
                  mode === "register"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <UserPlus className="h-3.5 w-3.5" />
                Sign Up
              </button>
            )}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-xl border border-red-500/30 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
          >
            {error}
          </div>
        )}

        {mode === "password" && (
          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="loginUsername" className="text-sm font-medium">
                Username
              </label>
              <input
                id="loginUsername"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="loginPassword" className="text-sm font-medium">
                Password
              </label>
              <div className="relative">
                <input
                  id="loginPassword"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="h-11 w-full rounded-xl border bg-background pl-3.5 pr-11 text-sm outline-none ring-ring focus:ring-2"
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

            <button
              type="submit"
              disabled={submitting}
              className="h-11 w-full rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition hover:opacity-95 disabled:opacity-60"
            >
              {submitting ? "Signing in…" : "Sign In"}
            </button>
          </form>
        )}

        {mode === "pin" && (
          <form onSubmit={handlePinSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="pinUsername" className="text-sm font-medium">
                Username
              </label>
              <input
                id="pinUsername"
                type="text"
                autoComplete="username"
                placeholder="Your username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="loginPin" className="text-sm font-medium">
                Enter PIN
              </label>
              <input
                id="loginPin"
                type="password"
                inputMode="numeric"
                pattern="\d{4,6}"
                maxLength={6}
                autoFocus
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
                className="h-12 w-full rounded-xl border bg-background px-4 text-center text-xl tracking-[0.45em] outline-none ring-ring focus:ring-2"
                placeholder="••••"
                required
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="h-11 w-full rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition hover:opacity-95 disabled:opacity-60"
            >
              {submitting ? "Unlocking…" : "Unlock"}
            </button>
          </form>
        )}

        {mode === "register" && (
          <form onSubmit={handleRegisterSubmit} className="space-y-3.5">
            <div className="space-y-1">
              <label htmlFor="regName" className="text-sm font-medium">
                Your name
              </label>
              <input
                id="regName"
                type="text"
                placeholder="e.g., Ayesha"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="regUsername" className="text-sm font-medium">
                Username
              </label>
              <input
                id="regUsername"
                type="text"
                autoComplete="username"
                placeholder="3-32 chars (letters, numbers, . _ -)"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
                required
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="regPassword" className="text-sm font-medium">
                Password <span className="text-xs text-muted-foreground">(min 8 chars)</span>
              </label>
              <input
                id="regPassword"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
                required
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="regConfirm" className="text-sm font-medium">
                Confirm password
              </label>
              <input
                id="regConfirm"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm outline-none ring-ring focus:ring-2"
                required
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="regPin" className="text-sm font-medium">
                Quick PIN <span className="text-xs text-muted-foreground">(optional, 4–6 digits)</span>
              </label>
              <input
                id="regPin"
                type="password"
                inputMode="numeric"
                maxLength={6}
                placeholder="••••"
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
                className="h-11 w-full rounded-xl border bg-background px-3.5 text-sm tracking-widest outline-none ring-ring focus:ring-2"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="h-11 w-full rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition hover:opacity-95 disabled:opacity-60"
            >
              {submitting ? "Creating account…" : "Create Account"}
            </button>
          </form>
        )}

        <div className="mt-6 flex items-center justify-center gap-2 text-xs text-muted-foreground">
          <ShieldCheck className="h-3.5 w-3.5 text-primary" />
          <span>Private per-user financial workspace</span>
        </div>
      </div>
    </div>
  );
}
