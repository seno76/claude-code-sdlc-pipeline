import { register } from "../src/auth/register";
import { describe, it, expect, vi } from "vitest";

vi.mock("../src/notify/mailer");

describe("T-014", () => {
  it("S1 returns id", async () => {
    const res = await register("a@b.c");
    expect(res.id).toBeGreaterThan(0);
  });
});
