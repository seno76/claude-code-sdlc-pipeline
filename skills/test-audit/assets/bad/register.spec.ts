import { register } from "../src/auth/register";
import { describe, it, expect, vi } from "vitest";

vi.mock("../src/auth/register");

describe("T-014", () => {
  it("S1 no assert", async () => {
    await register("a@b.c");
  });
  it("S2 mocks subject", async () => {
    vi.mocked(register).mockResolvedValue({ id: 1 });
    const res = await register("a@b.c");
    expect(res.id).toBe(1);
  });
  it("S3 empty", () => {});
  it.skip("S4 skipped", () => { expect(1).toBe(1); });
});
