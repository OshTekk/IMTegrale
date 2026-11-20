import type { LeaderboardSimulationUeResponse } from "../generated/api/types.gen";

export type ProjectionTarget = "ue" | "average";

function passAverageCents(average: number) {
  // Match Python round(value, 2). Only odd eighths are exact half-cent ties in binary.
  if ((average * 8) % 2 === 1) {
    const floor = Math.floor(average * 100);
    return floor + (floor % 2);
  }
  return Math.round(Number(average.toFixed(2)) * 100);
}

export function projectTarget(
  ues: LeaderboardSimulationUeResponse[],
  code: string,
  mode: ProjectionTarget,
  target: number,
) {
  const selected = ues.find((ue) => ue.code === code);
  const targetCents = Math.round(target * 100);
  if (!selected || targetCents / 100 !== target || target < 0 || target > 20) return null;

  const totalWeight = ues.reduce((sum, ue) => sum + ue.credits, 0);
  if (selected.credits <= 0 || totalWeight <= 0) return null;

  const averageAt = (gradeCents: number) => {
    const total = ues.reduce((sum, ue) => sum + (ue === selected ? gradeCents / 100 : ue.average) * ue.credits, 0);
    return passAverageCents(total / totalWeight);
  };
  if (mode === "ue") return { grade: target, average: averageAt(targetCents) / 100 };
  if (averageAt(2000) < targetCents) return null;

  let low = 0;
  let high = 2000;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (averageAt(mid) >= targetCents) high = mid;
    else low = mid + 1;
  }
  return { grade: low / 100, average: averageAt(low) / 100 };
}

export function denseRankGain(peerScores: number[], current: number, projected: number) {
  const distinct = [...new Set(peerScores)];
  const currentRank = 1 + distinct.filter((score) => score > current).length;
  const rank = 1 + distinct.filter((score) => score > projected).length;
  return { rank, gain: currentRank - rank };
}
