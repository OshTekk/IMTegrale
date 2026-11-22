import { FileDown } from "lucide-react";
import { Link } from "react-router-dom";
import { formatDate, formatNumber, relativeDate } from "../../lib/format";
import { syncSourceStates } from "../../lib/sync";
import type { Dashboard, ManualSyncStatus } from "../../types";

export function ResultsSummary({
  summary,
  sources,
  canDownloadReport,
}: {
  summary: Dashboard["summary"];
  sources: ManualSyncStatus["sources"] | undefined;
  canDownloadReport: boolean;
}) {
  return (
    <section className="results-summary" aria-label="Synthèse des résultats">
      <div className="results-summary-heading">
        <h2>Synthèse académique</h2>
        {canDownloadReport && (
          <Link className="secondary-button" to="/ues/releve" viewTransition>
            <FileDown size={17} aria-hidden="true" /> Relevé académique
          </Link>
        )}
      </div>
      <dl>
        <div>
          <dt>Moyenne</dt>
          <dd>{formatNumber(summary.average, " /20")}</dd>
        </div>
        <div>
          <dt>GPA</dt>
          <dd>{formatNumber(summary.gpa, " /4")}</dd>
        </div>
        <div>
          <dt>ECTS validés</dt>
          <dd>{formatNumber(summary.validated_credits)}</dd>
        </div>
      </dl>
      {sources && (
        <ul className="results-source-list" role="list" aria-label="Sources des résultats">
          {(["pass", "competences"] as const).map((key) => {
            const { state, refreshed_at: refreshedAt } = sources[key];
            const status =
              state === "failed"
                ? "Échec du dernier import"
                : state === "fresh"
                  ? "Import réussi"
                  : syncSourceStates[state];
            return (
              <li key={key}>
                <strong>{key === "pass" ? "PASS" : "COMPÉTENCES"}</strong>
                <span>{status}</span>
                <span className="results-source-publication">
                  {refreshedAt ? (
                    <>
                      Dernière publication{" "}
                      <time dateTime={refreshedAt} title={formatDate(refreshedAt)}>
                        {relativeDate(refreshedAt)}
                      </time>
                    </>
                  ) : (
                    "Aucune publication datée"
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
