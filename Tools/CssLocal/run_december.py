"""Fresh full coding with approved December rules, all 38 codes and isolated input snapshots."""
import argparse
from contextlib import closing, redirect_stdout, redirect_stderr
from datetime import datetime
import json
from pathlib import Path
import sys
import traceback
import uuid

import css_local as css
from run_all import snapshot, RunOutput

RUN_NAME = "CSS-20261211"
REVISION = "2026-12-11"
PROFILE = {**css.PROFILE, "candidateLimit": 38, "allCandidates": True, "responseTokenLimit": 4096}
# Real model canaries, deliberately bypassing local exact-text rules.
ACCEPTANCE = [
    ("gute Kommunikation", 9, {"38": "Positiv"}),
    ("kommunikation könnte besser sein", 7, {"38": "Negativ"}),
    ("App und Auszahlungen", 8, {"24": "Neutral", "37": "Neutral"}),
    ("Abwicklung, Auszahlung", 9, {"37": "Neutral"}),
    ("on peut toujours faire mieux....", 8, {"35": "Neutral"}),
    ("Pour l’instant rien à redire", 9, {"35": "Neutral"}),
    ("Keine negativen Erfahrungen gemacht", 9, {"32": "Positiv"}),
    ("Es ist preiswert.", 5, {"6": "Positiv"}),
    ("Wird immer teurer", 8, {"6": "Negativ"}),
    ("Rien à déclarer", 8, {"34": "Neutral"}),
]


def acceptance(root, endpoint, force=False):
    call = css.gateway_client(endpoint, prompt_key=True)
    preview = css.check_preflight(call, REVISION, PROFILE)
    marker = {"profile": PROFILE, "revision": REVISION, "prompt": preview["systemPromptSha256"]}
    path = root / "gateway-acceptance.json"
    if path.exists() and not force:
        previous = json.loads(path.read_text(encoding="utf-8"))
        if previous.get("marker") == marker and previous.get("passed") is True:
            print("Abnahmetest für diesen Prompt bereits bestanden.", flush=True)
            return preview, call
    dashboard = "CSS-Acceptance-20261211-" + uuid.uuid4().hex
    checks = []
    for index, (text, score, expected) in enumerate(ACCEPTANCE, 1):
        row = dict(id=10000000 + index, intnr=0, month=202612, text=text, score=score)
        actual = css.gateway_result(call, row, dashboard)
        passed = actual["codes"] == expected and not actual["review"]
        checks.append(dict(text=text, score=score, expected=expected, actual=actual, passed=passed))
        print(f"Abnahme {index}/{len(ACCEPTANCE)}: {'OK' if passed else 'ABWEICHUNG'} – {text}", flush=True)
    report = dict(marker=marker, passed=all(check["passed"] for check in checks), checks=checks)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not report["passed"]:
        raise ValueError(f"Gateway-Abnahme nicht bestanden. Kein Gesamtlauf gestartet. Details: {path}")
    return preview, call


def prepare(db, data, root, sources=None):
    delivery = data / "Deliveries" / RUN_NAME / "Inbox"
    if sources is None:
        delivery.mkdir(parents=True, exist_ok=True)
        sources = sorted(delivery.glob("*.sav"))
    else:
        sources = list(sources)
    if not sources:
        raise ValueError(f"Neue vollständige Original-SAV-Datei hier ablegen: {delivery}")
    rules = data / "manual-rules-20261211.json"
    if not rules.is_file():
        raise ValueError(f"Freigegebene Regeldatei fehlt: {rules}")
    codebook = Path(css.__file__).resolve().parents[2] / "AIGateway.CSS/Codebooks/css-codes.imported.json"
    manifest = dict(run=root.name, revision=REVISION, profile=PROFILE, rulesSha256=css.file_sha256(rules),
                    codebookSha256=css.file_sha256(codebook),
                    sources=[dict(name=source.name, sha256=css.file_sha256(source)) for source in sources])
    # Pin before changing snapshots or importing. Resuming must use exactly the same delivery.
    css.remember(db, "approved December inputs", css.json_text(manifest))
    for folder in ("Inputs", "Inbox", "_done", "Outbox"):
        (root / folder).mkdir(exist_ok=True)
    fixed_rules = root / "Inputs" / rules.name
    snapshot(rules, fixed_rules, manifest["rulesSha256"])
    originals = []
    for source, entry in zip(sources, manifest["sources"], strict=True):
        _, metadata = css.pyreadstat.read_sav(source, metadataonly=True)
        if any(name.upper().startswith("CSS_") for name in metadata.column_names):
            raise ValueError(f"Original-SAV ohne vorhandene CSS-Ergebnisvariablen erforderlich: {source}")
        target = root / ("_done" if (root / "_done" / source.name).exists() else "Inbox") / source.name
        snapshot(source, target, entry["sha256"])
        originals.append(target)
    css.import_data(db, originals, None)  # Deliberately no old October/model seed.
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = dict(db.execute("SELECT COUNT(*) total,COUNT(result) completed,MIN(month) firstMonth,MAX(month) lastMonth FROM answers").fetchone())
    print("Gesamtbestand:", counts, flush=True)
    if counts["total"] == 0:
        raise ValueError("Keine auswertbaren Aussagen gefunden; Eingabespalten prüfen")
    return fixed_rules


def quality_report(db, root):
    cases = []
    durations = []
    assignments = 0
    for row in db.execute("SELECT * FROM answers ORDER BY id"):
        result = json.loads(row["result"]) if row["result"] else None
        if result is not None:
            assignments += len(result["codes"])
            if isinstance(result.get("processingMs"), (int, float)) and result["processingMs"] >= 0:
                durations.append(result["processingMs"])
        if result is None or not result["codes"] or result["review"]:
            cases.append(dict(id=row["id"], intnr=row["intnr"], month=row["month"], text=row["text"], result=result))
    summary = dict(db.execute("SELECT COUNT(*) total,COUNT(result) completed FROM answers").fetchone())
    summary.update(reviewOrMissing=len(cases), withoutCodes=sum(x["result"] is not None and not x["result"]["codes"] for x in cases),
                   codeAssignments=assignments, measuredStatements=len(durations),
                   averageProcessingSeconds=sum(durations) / len(durations) / 1000 if durations else None,
                   customerRelease=False, cases=cases)
    (root / "quality-report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def run(args):
    root = args.data / "Runs" / RUN_NAME
    root.mkdir(parents=True, exist_ok=True)
    (root / "Logs").mkdir(exist_ok=True)
    logpath = root / "Logs" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6] + ".log")
    with css.locked(root), closing(css.open_db(root)) as db, logpath.open("w", encoding="utf-8") as log:
        with redirect_stdout(RunOutput(sys.stdout, log)), redirect_stderr(RunOutput(sys.stderr, log)):
            try:
                if args.check_gateway:
                    acceptance(root, args.gateway, force=True)
                    return
                rules = prepare(db, args.data, root)
                if args.prepare_only:
                    print("Import geprüft. Noch keine neuen Kodierungen oder SAV-Ausgaben erstellt.")
                    return
                preview, call = acceptance(root, args.gateway)
                css.remember(db, "gateway prompt", preview["systemPromptSha256"])
                try:
                    css.process_inbox(db, root, args.gateway, rules, None, prompt_key=True,
                                      required_feedback_revision=REVISION, expected_profile=PROFILE, gateway_call=call)
                finally:
                    summary = quality_report(db, root)
                if summary['completed'] != summary['total']:
                    raise ValueError("Offene Kodierungen vorhanden; quality-report.json prüfen")
                print(f"Technisch abgeschlossen. SAV-Ausgaben: {root / 'Outbox'}")
                print(f"Vor Kundenübergabe fachlich prüfen: {summary['reviewOrMissing']} Fälle, davon {summary['withoutCodes']} ohne Code. Details: quality-report.json")
            except Exception:
                traceback.print_exc()
                raise SystemExit(f"Lauf unterbrochen; gespeicherte Ergebnisse bleiben erhalten. Protokoll: {logpath}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("D:/AI/Data/CSS"))
    parser.add_argument("--gateway", default="http://127.0.0.1:5000/api")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare-only", action="store_true")
    modes.add_argument("--check-gateway", action="store_true")
    run(parser.parse_args())
