"""Exercise the sealed candidate against the local PASS and HUB fixtures."""

import json
import subprocess
from pathlib import Path
from time import monotonic, sleep

LAB = Path("/run/botnote-lab")
MODE = LAB / "business-mode"
GOLDEN = Path("/opt/botnote-lab/support/golden")
PASS_PROFILE_ENTRY = "/opdotnet/eplug/annuaire/accueil.aspx"
PASS_PROFILE_DOSSIER = "/opdotnet/eplug/annuaire/navigation/dossier/synthetic.opx"


def official_row(code, credits):
    return {
        "nom": f"UE synthétique {code}", "semestre": "Semestre 2", "valide": "Validé",
        "code": f"FIP-{code}-BR-2026", "grade_calcule": "B",
        "credit_presente": credits, "credit_calcule": credits,
    }


def fixture_response(host, path, cookie):
    if host == "pass.imt-atlantique.fr":
        if path == PASS_PROFILE_ENTRY:
            return f'<iframe id="frm0" src="{PASS_PROFILE_DOSSIER}"></iframe>', "text/html"
        if path == PASS_PROFILE_DOSSIER:
            fields = {
                "PRENOM": "Fixture",
                "NOM": "Student",
                "IMTA_CAMPUS_COUR": "Rennes",
                "IMTA_CURSUS_PRIMO_INSCRIPTION": "FIP",
                "IMTA_DATE_SORTIE_PREV": "2028",
            }
            profile = "".join(
                f'<div id="{field}"></div><div class="form_fieldValue">{value}</div>'
                for field, value in fields.items()
            )
            return profile, "text/html"
    if not MODE.exists():
        return None
    mode = MODE.read_text()
    if host == "pass.imt-atlantique.fr" and path == "/OpDotNet/synthetic-export":
        filename = "pass-tronque.html" if mode == "truncated" else "pass-multipages.html"
        return (GOLDEN / filename).read_text(), "text/html"
    if host == "hub.imt-atlantique.fr" and path == "/comp2/" and "fictional-hub=opaque" in cookie:
        return "<html>Fixture HUB authentifié</html>", "text/html"
    if host == "hub.imt-atlantique.fr" and path == "/comp2/back/api/resultat_ue/1":
        rows = [official_row("ELP110", 6)]
        if mode == "partial":
            rows.append(official_row("ZZZ999", ""))
        return json.dumps({"data": rows}), "application/json"
    return None


def verify_business(client, browser, request, addr, socket_dir):
    api = f"{addr}/api/v1"
    headers = {"Origin": addr, "X-CSRF-Token": client.cookies["__Host-botnote_csrf"]}

    def send(path, method="GET", expected=200, **kwargs):
        response = request(client, api + path, method, **kwargs)
        assert response.status_code == expected, (path, response.status_code, response.text)
        return response.json()

    def fixture_sql(statement):
        subprocess.run(
            ["runuser", "-u", "postgres", "--", "/usr/lib/postgresql/15/bin/psql", "-Xq", "-v", "ON_ERROR_STOP=1",
             "-h", socket_dir, "-d", "botnote_test", "-c", statement], check=True, timeout=5,
        )

    def synchronize(mode):
        MODE.write_text(mode)
        fixture_sql("UPDATE accounts SET sync_cooldown_until=NULL WHERE imt_username='student@example.test'")
        job = send("/sync", "POST", expected=202, headers=headers, json={})["request_id"]
        deadline = monotonic() + 40
        while monotonic() < deadline:
            status = send("/sync/status")["last_request"]
            if status and status["request_id"] == job and status["status"] in {"succeeded", "failed"}:
                return status
            sleep(0.5)
        raise AssertionError(f"timeout for synthetic sync mode {mode}")

    try:
        full = synchronize("full")
        assert full["status"] == "succeeded", full
        dashboard = send("/dashboard")
        ues = {ue["code"]: ue for ue in dashboard["ues"]}
        assert ues["ELP110"]["average"] == 11.68 and "ELP111" not in ues, ues
        assert ues["ELP110"]["credits_ects"] == 6, ues["ELP110"]
        version = send("/leaderboard")["consent_version"]
        send("/leaderboard/participation", "POST", expected=201, headers=headers, json={
            "consent_version": version, "acknowledge_visibility": True, "acknowledge_wait": True,
        })
        fixture_sql("UPDATE leaderboard_profiles SET ranking_visible_at=now()-interval '1 second' "
                    "WHERE account_id=(SELECT id FROM accounts WHERE imt_username='student@example.test')")

        partial = synchronize("partial")
        assert partial["status"] == "succeeded", partial
        dashboard = send("/dashboard")
        assert dashboard["ues"][0]["credits_ects"] == 6
        sources = dashboard["account"]["manual_sync"]["sources"]
        competences = sources["competences"]
        assert (competences["state"], competences["accepted"], competences["invalid_credits"]) == (
            "partial", 1, 1,
        ), competences
        for metric in ("gpa", "average"):
            board = send("/leaderboard", params={"metric": metric})["board"]
            assert board["owner_rank"] == {"status": "ranked", "rank": 1}, board
            scores = [entry["score"] for entry in board["entries"] if entry["is_self"]]
            assert len(scores) == 1 and scores[0] > 0, scores
            if metric == "average":
                assert scores == [11.68], scores

        truncated = synchronize("truncated")
        assert (truncated["status"], truncated["error_code"]) == ("failed", "PASS_REPORT_INCOMPLETE"), truncated
        after = send("/dashboard")
        assert after["ues"] == dashboard["ues"]
        assert after["account"]["manual_sync"]["sources"]["pass"] == {**sources["pass"], "state": "failed"}

        html = request(client, f"{addr}/results")
        assert html.status_code == 200 and 'id="root"' in html.text
        MODE.unlink()
        with browser() as other:
            assert request(other, api + "/auth/session").json() == {"authenticated": False}
            assert request(other, api + "/dashboard").status_code == 401
            accepted = request(other, api + "/auth/login/imt", "POST", json={
                "username": "queue@example.test", "password": "synthetic-password",
            })
            assert accepted.status_code == 202, (accepted.status_code, accepted.text)
            deadline = monotonic() + 40
            ticket = {"ticket": accepted.json()["ticket"]}
            while monotonic() < deadline:
                session = request(other, api + "/auth/login/imt/result", "POST", json=ticket)
                assert session.status_code == 200, (session.status_code, session.text)
                if session.json().get("authenticated"):
                    break
                sleep(0.5)
            else:
                raise AssertionError("timeout for second synthetic account")
            other_dashboard = request(other, api + "/dashboard")
            assert other_dashboard.status_code == 200
            assert {ue["code"] for ue in other_dashboard.json()["ues"]} == {"ABC123"}
            assert {ue["code"] for ue in send("/dashboard")["ues"]} == {"ELP110"}
    finally:
        MODE.unlink(missing_ok=True)
    print("BOTNOTE_0033_BUSINESS pass=11.68 truncated=preserved competences=partial rankings=gpa,average results=isolated", flush=True)
