import { useState } from "react";
import type { LeaderboardBoardResponse, LeaderboardSimulationUeResponse } from "../generated/api/types.gen";
import { formatNumber } from "../lib/format";
import { denseRankGain, projectTarget, type ProjectionTarget } from "../lib/rankProjection";

export function LeaderboardOwnerPanel({
  board,
  isChangingFilters,
}: {
  board: LeaderboardBoardResponse | null;
  isChangingFilters: boolean;
}) {
  const owner = board?.owner_rank;
  const staleAndHidden =
    owner?.status === "stale" && Boolean(board?.taf_filter) && !board?.entries.some((entry) => entry.is_self);
  const descriptions = {
    ranked: "Les scores identiques partagent le même rang dans ce classement (rang dense).",
    taf_filtered: "Le filtre TAF masque ta ligne. Ton rang reste celui du classement avant ce filtre.",
    campus_filtered: "Ton campus est exclu par le filtre sélectionné. Choisis ton campus ou tous les campus.",
    stale: "Ton dernier score est trop ancien pour être classé. Actualise tes résultats officiels.",
    unavailable: "Aucun score admissible pour ton profil dans ce classement. Vérifie tes résultats officiels.",
  };

  return (
    <section className="leaderboard-owner" aria-labelledby="leaderboard-owner-heading">
      <div>
        <h2 id="leaderboard-owner-heading">Ton rang</h2>
        <div role="status" aria-label="Position dans le classement">
          {owner ? (
            <>
              <p className="leaderboard-owner-rank">{owner.rank === null ? "Sans rang" : `Rang ${owner.rank}`}</p>
              <p>{descriptions[owner.status]}</p>
              {staleAndHidden && <p>Le filtre TAF masque ta ligne.</p>}
            </>
          ) : (
            <p>
              {isChangingFilters
                ? "Chargement du classement…"
                : "Le classement nécessite un cursus et une promotion confirmés."}
            </p>
          )}
        </div>
      </div>
      {board?.metric === "average" &&
        (board.simulation_ues?.length ? (
          <RankSimulation board={board} ues={board.simulation_ues} />
        ) : (
          <div>
            <h3>Simuler une note cible</h3>
            <p>La simulation sera disponible lorsque les notes PASS et les ECTS correspondront au score publié.</p>
          </div>
        ))}
    </section>
  );
}

function RankSimulation({ board, ues }: { board: LeaderboardBoardResponse; ues: LeaderboardSimulationUeResponse[] }) {
  const [mode, setMode] = useState<ProjectionTarget>("ue");
  const [code, setCode] = useState("");
  const [input, setInput] = useState("");
  const currentUe = ues.find((ue) => ue.code === code) ?? ues[0];
  if (!currentUe) return null;

  const target = Number(input.replace(",", "."));
  const valid = /^\d{1,2}(?:[.,]\d{1,2})?$/.test(input.trim()) && target >= 0 && target <= 20;
  const projection = valid ? projectTarget(ues, currentUe.code, mode, target) : null;
  const owner = board.entries.find((entry) => entry.is_self && entry.rank !== null);
  const rank =
    projection && owner && board.taf_filter === null
      ? denseRankGain(
          board.entries.filter((entry) => !entry.is_self && entry.rank !== null).map((entry) => entry.score),
          owner.score,
          projection.average,
        )
      : null;
  const places = Math.abs(rank?.gain ?? 0);

  return (
    <div className="leaderboard-projection">
      <h3>Simuler une note cible</h3>
      <p>
        Remplace la moyenne d’une UE déjà notée et conserve les autres notes et leurs ECTS. Le calcul reste sur cet
        appareil.
      </p>
      <div className="leaderboard-projection-fields">
        <label>
          Objectif
          <select value={mode} onChange={(event) => setMode(event.target.value === "average" ? "average" : "ue")}>
            <option value="ue">Note d’UE</option>
            <option value="average">Moyenne générale</option>
          </select>
        </label>
        <label>
          UE à simuler
          <select value={currentUe.code} onChange={(event) => setCode(event.target.value)}>
            {ues.map((ue) => (
              <option key={ue.code} value={ue.code}>
                {ue.code} · {formatNumber(ue.average)} / 20 · {formatNumber(ue.credits)} ECTS
              </option>
            ))}
          </select>
        </label>
        <label>
          {mode === "ue" ? "Note d’UE cible sur 20" : "Moyenne générale cible sur 20"}
          <input
            value={input}
            inputMode="decimal"
            onChange={(event) => setInput(event.target.value)}
            aria-invalid={Boolean(input.trim()) && !valid}
          />
        </label>
      </div>
      <div className="leaderboard-projection-result" role="status" aria-label="Résultat de la simulation">
        {input.trim() && !valid && <p>Saisis une note de 0 à 20, avec deux décimales au maximum.</p>}
        {valid && !projection && <p>Objectif impossible, même avec 20 / 20 dans cette UE.</p>}
        {projection && (
          <>
            {mode === "average" && (
              <p>
                Note minimale dans cette UE · <strong>{formatNumber(projection.grade)} / 20</strong>
              </p>
            )}
            <p>
              Moyenne projetée · <strong>{formatNumber(projection.average)} / 20</strong>
            </p>
            {rank && (
              <p>
                Rang dense projeté · <strong>{rank.rank}</strong> ·{" "}
                {places === 0
                  ? "rang inchangé"
                  : `${places} ${places === 1 ? "place" : "places"} ${rank.gain > 0 ? "gagnée" : "perdue"}${places === 1 ? "" : "s"}`}
              </p>
            )}
          </>
        )}
      </div>
      {board.taf_filter !== null ? (
        <p>Sélectionne tous les TAF pour projeter un gain de places.</p>
      ) : (
        !owner && <p>La projection de rang nécessite un rang actuel dans ce classement.</p>
      )}
    </div>
  );
}
