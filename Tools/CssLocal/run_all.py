"""Start the approved complete CSS run with isolated data, immutable inputs and automatic SAV export."""
import argparse
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
import traceback
import uuid

import css_local as css

RUN_NAME = "CSS-20261201"
PROMPT_SHA256 = "6C5CB512E371220C62D75CDFB97E9087F273FE10E9BC8FC115C698FA1E413088"


class RunOutput:
    def __init__(self, console, logfile):
        self.console = console
        self.logfile = logfile

    def write(self, text):
        self.console.write(text)
        self.logfile.write(text)
        self.logfile.flush()
        return len(text)

    def flush(self):
        self.console.flush()
        self.logfile.flush()

    def isatty(self):
        return self.console.isatty()


def source_files(data):
    sources = {}
    digests = {}
    for folder in ("Inbox", "_done"):
        for source in sorted((data / folder).glob("*.sav")):
            digest = css.file_sha256(source)
            if source.name in sources:
                if digests[source.name] != digest:
                    raise ValueError(f"Different files with the same name in Inbox and _done: {source.name}")
                continue
            _, metadata = css.pyreadstat.read_sav(source, metadataonly=True)
            if "CSS_STATUS" in metadata.column_names:
                raise ValueError(f"An exported result was placed among the originals: {source}")
            if not set(css.FIELDS) <= set(metadata.column_names):
                raise ValueError(f"Missing CSS source variables: {source}")
            sources[source.name] = source
            digests[source.name] = digest
    if not sources:
        raise ValueError("No original SAV files found in D:/AI/Data/CSS/Inbox or _done")
    return sources, digests


def snapshot(source, target, digest):
    if target.exists():
        if css.file_sha256(target) != digest:
            raise ValueError(f"Input snapshot has changed: {target}")
        return
    temporary = target.with_name(target.name + "." + uuid.uuid4().hex + ".part")
    try:
        shutil.copyfile(source, temporary)
        if css.file_sha256(temporary) != digest:
            raise ValueError(f"Source changed while copying: {source}")
        temporary.rename(target)
    finally:
        temporary.unlink(missing_ok=True)


def prepare(db, data, root):
    sources, digests = source_files(data)
    files = [
        {"name": name, "sha256": digests[name]} for name in sorted(sources)
    ]
    rules = data / "manual-rules-20261201.json"
    seed = data / "october-results-20261201.json"
    if not rules.is_file() or not seed.is_file():
        raise ValueError("Place manual-rules-20261201.json and october-results-20261201.json in the CSS data directory")
    manifest = {
        "run": RUN_NAME, "sources": files, "rulesSha256": css.file_sha256(rules),
        "seedSha256": css.file_sha256(seed), "expectedPromptSha256": PROMPT_SHA256,
    }
    css.remember(db, "approved production inputs", css.json_text(manifest))
    for directory in ("Inbox", "_done", "Outbox", "Inputs", "Logs"):
        (root / directory).mkdir(exist_ok=True)
    for name, source in sources.items():
        target = root / ("_done" if (root / "_done" / name).exists() else "Inbox") / name
        snapshot(source, target, digests[name])
    fixed_rules = root / "Inputs" / rules.name
    fixed_seed = root / "Inputs" / seed.name
    snapshot(rules, fixed_rules, manifest["rulesSha256"])
    snapshot(seed, fixed_seed, manifest["seedSha256"])
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    originals = [root / ("_done" if (root / "_done" / name).exists() else "Inbox") / name
                 for name in sorted(sources)]
    css.import_data(db, originals, fixed_seed)
    counts = dict(db.execute(
        "SELECT COUNT(*) total, COUNT(result) completed FROM answers"
    ).fetchone())
    pending = db.execute("SELECT * FROM answers WHERE result IS NULL").fetchall()
    rules_data = json.loads(fixed_rules.read_text(encoding="utf-8"))
    manual = sum(css.manual_result(rules_data, row) is not None for row in pending)
    print(f"Gesamtbestand: {counts['total']} eindeutige Aussagen; "
          f"{counts['completed']} Ergebnisse vorhanden; {manual} offene Regeltreffer; "
          f"{len(pending) - manual} offene Modellanfragen.", flush=True)
    return fixed_rules, fixed_seed


def run(args):
    root = args.data / "Runs" / RUN_NAME
    root.mkdir(parents=True, exist_ok=True)
    (root / "Logs").mkdir(exist_ok=True)
    logfile = root / "Logs" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6] + ".log")
    with css.locked(root), closing(css.open_db(root)) as db, logfile.open("w", encoding="utf-8") as log:
        with redirect_stdout(RunOutput(sys.stdout, log)), redirect_stderr(RunOutput(sys.stderr, log)):
            try:
                print(f"Freigegebener CSS-Gesamtlauf: {root}", flush=True)
                rules, seed = prepare(db, args.data, root)
                css.remember(db, "gateway prompt", PROMPT_SHA256)
                if args.prepare_only:
                    print("Import und Eingaben geprüft. Modellaufrufe und SAV-Ausgabe starten mit Start-Gesamtlauf.cmd.")
                    return
                css.process_inbox(db, root, args.gateway, rules, seed, prompt_key=True)
                counts = dict(db.execute("SELECT COUNT(*) total, COUNT(result) completed FROM answers").fetchone())
                if counts["total"] != counts["completed"]:
                    raise ValueError("There are still answers without completed results")
                summary = {
                    **counts,
                    "codeAssignments": sum(len(json.loads(row["result"])["codes"])
                                           for row in db.execute("SELECT result FROM answers")),
                    "review": db.execute("SELECT COUNT(*) FROM answers WHERE json_extract(result,'$.review')=1").fetchone()[0],
                    "outputs": [
                        {"filename": row["filename"], "sourceSha256": row["source_sha256"],
                         "outputSha256": row["output_sha256"]}
                        for row in db.execute("SELECT * FROM deliveries ORDER BY filename")
                    ],
                }
                (root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"Gesamtlauf abgeschlossen. Ergebnisse: {root / 'Outbox'}", flush=True)
            except Exception:
                traceback.print_exc()
                raise SystemExit(f"Lauf unterbrochen. Details im Protokoll: {logfile}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("D:/AI/Data/CSS"))
    parser.add_argument("--gateway", default="http://127.0.0.1:5000/api")
    parser.add_argument("--prepare-only", action="store_true")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
