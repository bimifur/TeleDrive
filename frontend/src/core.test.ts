import { test, expect, vi } from "vitest";
vi.stubGlobal("localStorage", {});
const { params, size } = await import("./core");
test("format sizes", () => {
  expect(size(0)).toEqual("0 B");
  expect(size(1024 ** 3)).toEqual("1 GiB");
});
test("query encoding", () => {
  expect(params({ parent: null, q: "a+b", offset: 0 })).toBe(
    "q=a%2Bb&offset=0",
  );
});
