export interface AuthStatusResponse {
  initialized: boolean;
  authenticated: boolean;
  allow_registration?: boolean;
  pin_enabled: boolean;
  is_remote: boolean;
  app_name: string;
  version: string;
}

export interface AuthUserInfo {
  id: string;
  username: string;
  display_name: string;
  pin_enabled: boolean;
  created_at: string;
}

export interface SessionInfo {
  id: string;
  device_label: string | null;
  ip_address: string | null;
  is_remote: boolean;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface AuthMeResponse {
  user: AuthUserInfo;
  csrf_token: string;
  session: SessionInfo;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}
