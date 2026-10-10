// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { client } from "../generated/api/client.gen";
import { authCompleteSecuritySetup, authSessionStatus } from "../generated/api/sdk.gen";
import { ApiError } from "./api";
import { apiData, throwOnApiError } from "./generatedApi";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("generated API client", () => {
  it("uses same-origin credentials and returns typed response data", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          authenticated: false,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const session = await apiData(authSessionStatus({ throwOnError: throwOnApiError }));

    expect(session).toEqual({ authenticated: false });
    const request = fetchMock.mock.calls[0]?.[0];
    expect(request).toBeInstanceOf(Request);
    expect((request as Request).credentials).toBe("same-origin");
  });

  it("normalizes stable server errors without leaking extra fields", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: {
              code: "PRIMARY_AUTH_REQUIRED",
              message: "Authentification primaire requise",
              private_debug: "secret",
            },
          }),
          { status: 403, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const error = await apiData(authCompleteSecuritySetup({ throwOnError: throwOnApiError })).catch(
      (value: unknown) => value,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 403,
      code: "PRIMARY_AUTH_REQUIRED",
      message: "Authentification primaire requise",
    });
  });
});

describe("shared API boundary regressions", () => {
  it.each([
    ["/api/v1/settings", "student-token"],
    ["/api/v1/admin/settings", "admin-token"],
  ])("selects the exact CSRF cookie namespace for %s", async (url, token) => {
    vi.spyOn(document, "cookie", "get").mockReturnValue(
      "evilbotnote_csrf=attacker; botnote_csrf=legacy; __Host-botnote_csrf=student%2Dtoken; " +
        "botnote_admin_csrf=legacy-admin; __Host-botnote_admin_csrf=admin%2Dtoken",
    );
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response("{}", { headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    await client.post({ url, body: {}, throwOnError: true });
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(request.headers.get("X-CSRF-Token")).toBe(token);
    expect(request.credentials).toBe("same-origin");
    expect(request.headers.get("Accept")).toBe("application/json");
  });

  it.each(["", "__Host-botnote_csrf=%; botnote_csrf=fallback"])(
    "does not synthesize a CSRF token from missing or malformed authority: %s",
    async (cookie) => {
      vi.spyOn(document, "cookie", "get").mockReturnValue(cookie);
      const fetchMock = vi.fn().mockResolvedValue(new Response("{}"));
      vi.stubGlobal("fetch", fetchMock);
      await client.post({ url: "/api/v1/settings", throwOnError: true });
      expect((fetchMock.mock.calls[0]?.[0] as Request).headers.has("X-CSRF-Token")).toBe(false);
    },
  );

  it("does not attach a CSRF token to reads", async () => {
    vi.spyOn(document, "cookie", "get").mockReturnValue("__Host-botnote_csrf=token");
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}"));
    vi.stubGlobal("fetch", fetchMock);
    await apiData(authSessionStatus({ throwOnError: throwOnApiError }));
    expect((fetchMock.mock.calls[0]?.[0] as Request).headers.has("X-CSRF-Token")).toBe(false);
  });

  it.each([
    ["/api/v1/auth/session", "botnote:unauthorized"],
    ["/api/v1/admin/settings", "botnote:admin-unauthorized"],
    ["/api/v1/auth/login/imt", null],
    ["/api/v1/auth/login/passkey", null],
    ["/api/v1/auth/login/token", null],
    ["/api/v1/admin/auth/passkey", null],
    ["/api/v1/auth/pass/reconnect", null],
  ])("preserves the session-expiry event policy for %s", async (url, event) => {
    const dispatch = vi.spyOn(window, "dispatchEvent");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Session absente" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    await expect(client.get({ url, throwOnError: true })).rejects.toMatchObject({
      status: 401,
      message: "Session absente",
    });
    expect(dispatch.mock.calls.map(([value]) => value.type)).toEqual(event ? [event] : []);
  });

  it("preserves reverification and retry metadata without exposing extra fields", async () => {
    const dispatch = vi.spyOn(window, "dispatchEvent");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: {
              code: "STUDENT_REVERIFICATION_REQUIRED",
              message: "Vérification requise",
              metadata: { retry_after_seconds: 30, available_at: "2026-10-10T10:00:00Z" },
              private_debug: "not-public",
            },
          }),
          { status: 403, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    const error = await client.get({ url: "/api/v1/settings", throwOnError: true }).catch((value: unknown) => value);
    expect(error).toMatchObject({
      status: 403,
      code: "STUDENT_REVERIFICATION_REQUIRED",
      retryAfterSeconds: 30,
      availableAt: "2026-10-10T10:00:00Z",
    });
    expect(error).not.toHaveProperty("private_debug");
    expect(dispatch.mock.calls.map(([value]) => value.type)).toEqual(["botnote:learning-reverify"]);
  });

  it("propagates request cancellation and preserves the existing network-error contract", async () => {
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(
        (request: Request) =>
          new Promise((_resolve, reject) => {
            request.signal.addEventListener("abort", () => reject(new DOMException("Cancelled", "AbortError")));
            controller.abort();
            expect(request.signal.aborted).toBe(true);
          }),
      ),
    );
    await expect(
      apiData(authSessionStatus({ signal: controller.signal, throwOnError: throwOnApiError })),
    ).rejects.toMatchObject({ name: "ApiError", status: 0, message: "Erreur HTTP 0" });
  });

  it("preserves Error messages for network failures without dispatching session expiry", async () => {
    const dispatch = vi.spyOn(window, "dispatchEvent");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network unavailable")));
    await expect(apiData(authSessionStatus({ throwOnError: throwOnApiError }))).rejects.toMatchObject({
      name: "ApiError",
      status: 0,
      message: "Network unavailable",
    });
    expect(dispatch).not.toHaveBeenCalled();
  });
});
