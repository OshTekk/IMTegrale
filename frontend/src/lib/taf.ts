import type { TafWish } from "../types";

export function reorderTafWishes(items: TafWish[], index: number, direction: -1 | 1): TafWish[] {
  const nextIndex = index + direction;
  if (index < 0 || index >= items.length || nextIndex < 0 || nextIndex >= items.length) return items;
  const next = items.slice();
  const moved = next.splice(index, 1)[0];
  if (!moved) return items;
  next.splice(nextIndex, 0, moved);
  return next.map((wish, position) => ({ ...wish, rank: position + 1 }));
}

export function withTafRank(items: TafWish[]): Array<{ code: TafWish["code"]; rank: number }> {
  return items.map((wish, index) => ({ code: wish.code, rank: index + 1 }));
}

export function sameTafOrder(left: TafWish[], right: TafWish[]): boolean {
  return left.length === right.length && left.every((wish, index) => wish.code === right[index]?.code);
}

export function tafPositionLabel(rank: number): string {
  return `V${rank}`;
}
