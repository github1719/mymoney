import type { ApiErrorEnvelope } from "@/types/auth";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;
  readonly isOffline: boolean;

  constructor(
    message: string,
    options: { status?: number; code?: string; details?: unknown; isOffline?: boolean } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status ?? 0;
    this.code = options.code ?? "unknown_error";
    this.details = options.details;
    this.isOffline = Boolean(options.isOffline);
  }
}

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

let inMemoryCsrfToken: string | null = null;
let onUnauthorizedHandler: (() => void) | null = null;
let onConnectivityChangeHandler: ((online: boolean) => void) | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler;
}

export function setConnectivityHandler(handler: ((online: boolean) => void) | null): void {
  onConnectivityChangeHandler = handler;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipAuthRedirect?: boolean } = {},
): Promise<T> {
  const { skipAuthRedirect = false, headers: rawHeaders, ...rest } = options;
  const method = (rest.method ?? "GET").toUpperCase();
  const headers = new Headers(rawHeaders);

  if (!headers.has("Content-Type") && rest.body && !(rest.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (MUTATING_METHODS.has(method) && inMemoryCsrfToken) {
    headers.set("X-CSRF-Token", inMemoryCsrfToken);
  }

  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...rest,
      method,
      headers,
      credentials: "include",
    });
    onConnectivityChangeHandler?.(true);
  } catch {
    onConnectivityChangeHandler?.(false);
    throw new ApiError(
      "Server unavailable. Reconnect to your MyMoney laptop server and try again.",
      { code: "server_unavailable", isOffline: true },
    );
  }

  if (response.status === 401 && !skipAuthRedirect) {
    inMemoryCsrfToken = null;
    onUnauthorizedHandler?.();
  }

  if (!response.ok) {
    let payload: ApiErrorEnvelope | null = null;
    try {
      payload = (await response.json()) as ApiErrorEnvelope;
    } catch {
      payload = null;
    }
    const message =
      payload?.error?.message ?? `Request failed with status ${response.status}`;
    const code = payload?.error?.code ?? `http_${response.status}`;
    throw new ApiError(message, {
      status: response.status,
      code,
      details: payload?.error?.details,
    });
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
