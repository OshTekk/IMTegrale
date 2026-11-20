import { client } from "../generated/api/client.gen";
import { ApiError, apiResponseError, readNamedCookie } from "./api";

type GeneratedResult<T> = {
  data: T;
  request: Request;
  response: Response;
};

function requestPath(request: Request | undefined): string {
  if (!request) return "";
  try {
    return new URL(request.url).pathname;
  } catch {
    return request.url;
  }
}

client.setConfig({
  baseUrl: typeof window === "undefined" ? "http://localhost" : window.location.origin,
  credentials: "same-origin",
  headers: { Accept: "application/json" },
  throwOnError: true,
});

client.interceptors.request.use((request) => {
  if (["GET", "HEAD", "OPTIONS"].includes(request.method.toUpperCase())) return request;
  const path = requestPath(request);
  const names = path.startsWith("/api/v1/admin/")
    ? ["__Host-botnote_admin_csrf", "botnote_admin_csrf"]
    : ["__Host-botnote_csrf", "botnote_csrf"];
  const csrf = readNamedCookie(names, typeof document === "undefined" ? "" : document.cookie);
  if (!csrf) return request;
  const headers = new Headers(request.headers);
  headers.set("X-CSRF-Token", csrf);
  return new Request(request, { headers });
});

client.interceptors.error.use((error, response, request) => {
  if (error instanceof ApiError) return error;
  const status = response?.status ?? 0;
  const path = requestPath(request);
  // A dashboard 403 is authoritative: the backend deletes the disabled account's session.
  const sessionExpired =
    (status === 403 && path === "/api/v1/dashboard") ||
    (status === 401 &&
      !path.includes("/auth/login") &&
      path !== "/api/v1/admin/auth/passkey" &&
      path !== "/api/v1/auth/pass/reconnect");
  return apiResponseError(
    error,
    status,
    sessionExpired ? (path.startsWith("/api/v1/admin/") ? "botnote:admin-unauthorized" : "botnote:unauthorized") : null,
  );
});

export async function apiData<T>(request: Promise<GeneratedResult<T>>): Promise<T> {
  return (await request).data;
}

export const throwOnApiError = true as const;
