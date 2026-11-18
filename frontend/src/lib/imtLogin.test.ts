// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { loginWithImt } from "./imtLogin";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("polls with the ticket and returns the session only after redemption", async () => {
  vi.useFakeTimers();
  const ticket = "a".repeat(43);
  const session = { authenticated: true, role: "owner", auth_method: "imt" };
  const requests: Array<{ path: string; body: unknown }> = [];
  const replies = [
    { status: 202, data: { ticket, expires_in: 300 } },
    { status: 200, data: { status: "pending" } },
    { status: 200, data: session },
  ];
  vi.stubGlobal("fetch", async (request: Request) => {
    expect(request.credentials).toBe("same-origin");
    requests.push({ path: new URL(request.url).pathname, body: await request.json() });
    const reply = replies.shift();
    if (!reply) throw new Error("Unexpected login request");
    return Response.json(reply.data, { status: reply.status });
  });
  const result = loginWithImt("synthetic@example.test", "synthetic-password");
  await vi.advanceTimersByTimeAsync(1_100);
  await expect(result).resolves.toEqual(session);
  expect(requests).toEqual([
    {
      path: "/api/v1/auth/login/imt",
      body: { username: "synthetic@example.test", password: "synthetic-password" },
    },
    { path: "/api/v1/auth/login/imt/result", body: { ticket } },
    { path: "/api/v1/auth/login/imt/result", body: { ticket } },
  ]);
});
