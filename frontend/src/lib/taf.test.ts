import { describe, expect, it } from "vitest";
import { reorderTafWishes, sameTafOrder, tafPositionLabel, withTafRank } from "./taf";
import type { TafWish } from "../types";

const wish = (code: TafWish["code"], rank: number): TafWish => ({
  code,
  rank,
  name: code,
  campus: "Brest",
  category: "CORE",
  display_category: "Cœur de métier",
});

describe("TAF wish ordering", () => {
  it("moves wishes with a keyboard-safe immutable operation", () => {
    const original = [wish("NetCloud", 1), wish("ILSD", 2), wish("OPE", 3)];

    expect(reorderTafWishes(original, 1, -1).map((item) => item.code)).toEqual(["ILSD", "NetCloud", "OPE"]);
    expect(reorderTafWishes(original, 1, 1).map((item) => item.code)).toEqual(["NetCloud", "OPE", "ILSD"]);
    expect(original.map((item) => item.code)).toEqual(["NetCloud", "ILSD", "OPE"]);
    expect(reorderTafWishes(original, 0, -1)).toBe(original);
  });

  it("serializes one complete canonical order", () => {
    const items = [wish("Cyber", 3), wish("NetCloud", 1), wish("ILSD", 2)];
    expect(withTafRank(items)).toEqual([
      { code: "Cyber", rank: 1 },
      { code: "NetCloud", rank: 2 },
      { code: "ILSD", rank: 3 },
    ]);
    expect(
      sameTafOrder(
        items,
        items.map((item) => ({ ...item })),
      ),
    ).toBe(true);
    expect(tafPositionLabel(4)).toBe("V4");
  });
});
