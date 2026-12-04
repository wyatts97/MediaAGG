import { ApiError, changePassword, getSources, onUnauthorized } from "./api";

function mockFetch(status: number, body: unknown = { detail: "nope" }) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok: status < 400, status, statusText: "x", json: async () => body,
  }));
}
afterEach(() => { vi.unstubAllGlobals(); onUnauthorized(null); });

test("401 on a normal call triggers the unauthorized handler", async () => {
  const h = vi.fn(); onUnauthorized(h); mockFetch(401);
  await expect(getSources()).rejects.toBeInstanceOf(ApiError);
  expect(h).toHaveBeenCalledOnce();
});

test("401 from changePassword does not log the user out", async () => {
  const h = vi.fn(); onUnauthorized(h);
  mockFetch(401, { detail: "Current password is incorrect" });
  await expect(changePassword("bad", "newpassword")).rejects.toMatchObject({
    status: 401, message: "Current password is incorrect",
  });
  expect(h).not.toHaveBeenCalled();
});
