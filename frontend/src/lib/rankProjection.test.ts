import { describe, expect, it } from "vitest";
import { denseRankGain, projectTarget } from "./rankProjection";

const ues = [
  { code: "SIT130", average: 12, credits: 2 },
  { code: "SIT140", average: 15, credits: 4 },
];

describe("note cible et rang dense", () => {
  it("pondère le scénario et calcule la note minimale pour atteindre une moyenne affichée", () => {
    expect(projectTarget(ues, "SIT130", "ue", 18)).toEqual({ grade: 18, average: 16 });
    expect(projectTarget(ues, "SIT130", "average", 16)).toEqual({ grade: 17.99, average: 16 });
    expect(projectTarget(ues, "SIT130", "average", 20)).toBeNull();
    expect(projectTarget(ues, "SIT130", "average", 0)).toEqual({ grade: 0, average: 10 });
    expect(projectTarget(ues, "SIT130", "ue", 20)).toEqual({ grade: 20, average: 16.67 });
    expect(projectTarget(ues, "SIT130", "ue", 20.01)).toBeNull();
    expect(projectTarget(ues, "SIT130", "ue", 12.001)).toBeNull();
  });

  it("recalcule le rang dense sans compter l'ancien score du propriétaire", () => {
    const peerScores = [17, 16, 16, 13];
    expect(denseRankGain(peerScores, 14, 16)).toEqual({ rank: 2, gain: 1 });
    expect(denseRankGain(peerScores, 14, 14)).toEqual({ rank: 3, gain: 0 });
    expect(denseRankGain(peerScores, 14, 12)).toEqual({ rank: 4, gain: -1 });
  });

  it("arrondit comme PASS sur les demi-centièmes exacts et les valeurs binaires voisines", () => {
    const equalWeights = [
      { code: "SIT130", average: 0, credits: 1 },
      { code: "SIT140", average: 0, credits: 1 },
    ];
    expect(projectTarget(equalWeights, "SIT130", "ue", 20.25)).toBeNull();
    expect(projectTarget(equalWeights, "SIT130", "ue", 16.25)?.average).toBe(8.12);
    expect(projectTarget(equalWeights, "SIT130", "ue", 16.75)?.average).toBe(8.38);
    expect(projectTarget(equalWeights, "SIT130", "ue", 16.03)?.average).toBe(8.02);
  });
});
