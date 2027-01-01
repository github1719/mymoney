import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  ApiError,
  apiRequest,
  setConnectivityHandler,
  setCsrfToken,
  setUnauthorizedHandler,
} from "@/services/api";
import type {
  AuthMeResponse,
  AuthStatusResponse,
  AuthUserInfo,
  SessionInfo,
} from "@/types/auth";

const LAST_USERNAME_KEY = "mymoney_last_username";

interface AuthContextValue {
  status: AuthStatusResponse | null;
  user: AuthUserInfo | null;
  session: SessionInfo | null;
  loading: boolean;
  serverOffline: boolean;
  refreshAuth: () => Promise<void>;
  setup: (input: {
    username: string;
    display_name: string;
    password: string;
    pin?: string;
  }) => Promise<void>;
  register: (input: {
    username: string;
    display_name: string;
    password: string;
    pin?: string;
  }) => Promise<void>;
  login: (input: { username: string; password: string }) => Promise<void>;
  loginWithPin: (pin: string, username?: string) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (user: AuthUserInfo) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<AuthStatusResponse | null>(null);
  const [user, setUser] = useState<AuthUserInfo | null>(null);
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [serverOffline, setServerOffline] = useState(false);

  const applyAuthenticated = useCallback((me: AuthMeResponse) => {
    qc.clear();
    setCsrfToken(me.csrf_token);
    setUser(me.user);
    setSession(me.session);
    try {
      window.localStorage.setItem(LAST_USERNAME_KEY, me.user.username);
    } catch {
      // ignore storage errors
    }
    setStatus((prev) =>
      prev
        ? { ...prev, initialized: true, authenticated: true, pin_enabled: me.user.pin_enabled }
        : prev,
    );
  }, [qc]);

  const clearAuth = useCallback(() => {
    qc.clear();
    setCsrfToken(null);
    setUser(null);
    setSession(null);
    setStatus((prev) => (prev ? { ...prev, authenticated: false } : prev));
  }, [qc]);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      const nextStatus = await apiRequest<AuthStatusResponse>("/api/v1/auth/status", {
        skipAuthRedirect: true,
      });
      setServerOffline(false);
      setStatus(nextStatus);
      if (nextStatus.authenticated) {
        const me = await apiRequest<AuthMeResponse>("/api/v1/auth/me", {
          skipAuthRedirect: true,
        });
        applyAuthenticated(me);
      } else {
        setCsrfToken(null);
        setUser(null);
        setSession(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setServerOffline(true);
      }
    } finally {
      setLoading(false);
    }
  }, [applyAuthenticated]);

  useEffect(() => {
    setUnauthorizedHandler(() => clearAuth());
    setConnectivityHandler((online) => setServerOffline(!online));
    void refreshAuth();

    const handleOffline = () => setServerOffline(true);
    const handleOnline = () => {
      setServerOffline(false);
      void refreshAuth();
    };
    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);
    return () => {
      setUnauthorizedHandler(null);
      setConnectivityHandler(null);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
    };
  }, [clearAuth, refreshAuth]);

  const setup = useCallback(
    async (input: {
      username: string;
      display_name: string;
      password: string;
      pin?: string;
    }) => {
      const me = await apiRequest<AuthMeResponse>("/api/v1/auth/setup", {
        method: "POST",
        body: JSON.stringify(input),
        skipAuthRedirect: true,
      });
      applyAuthenticated(me);
      setStatus((prev) =>
        prev
          ? { ...prev, initialized: true, authenticated: true, pin_enabled: me.user.pin_enabled }
          : {
              initialized: true,
              authenticated: true,
              pin_enabled: me.user.pin_enabled,
              is_remote: me.session.is_remote,
              app_name: "MyMoney",
              version: "0.2.0",
            },
      );
    },
    [applyAuthenticated],
  );

  const register = useCallback(
    async (input: {
      username: string;
      display_name: string;
      password: string;
      pin?: string;
    }) => {
      const me = await apiRequest<AuthMeResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(input),
        skipAuthRedirect: true,
      });
      applyAuthenticated(me);
      setStatus((prev) =>
        prev
          ? { ...prev, initialized: true, authenticated: true, pin_enabled: me.user.pin_enabled }
          : {
              initialized: true,
              authenticated: true,
              allow_registration: true,
              pin_enabled: me.user.pin_enabled,
              is_remote: me.session.is_remote,
              app_name: "MyMoney",
              version: "0.2.0",
            },
      );
    },
    [applyAuthenticated],
  );

  const login = useCallback(
    async (input: { username: string; password: string }) => {
      const me = await apiRequest<AuthMeResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(input),
        skipAuthRedirect: true,
      });
      applyAuthenticated(me);
    },
    [applyAuthenticated],
  );

  const loginWithPin = useCallback(
    async (pin: string, username?: string) => {
      const me = await apiRequest<AuthMeResponse>("/api/v1/auth/login/pin", {
        method: "POST",
        body: JSON.stringify({ pin, username: username?.trim() || undefined }),
        skipAuthRedirect: true,
      });
      applyAuthenticated(me);
    },
    [applyAuthenticated],
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        session,
        loading,
        serverOffline,
        refreshAuth,
        setup,
        register,
        login,
        loginWithPin,
        logout,
        setUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
