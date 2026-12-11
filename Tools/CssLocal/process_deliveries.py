"""Process versioned SAV deliveries from the fixed customer Input/Output folders."""
import argparse
from contextlib import closing, redirect_stdout, redirect_stderr
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import traceback
import uuid

import css_local as css
import run_december as runner
from run_all import snapshot, RunOutput


def processing_version(data):
    repo = Path(css.__file__).resolve().parents[2]
    files = [Path(__file__), Path(css.__file__), Path(runner.__file__), Path(css.__file__).with_name('run_all.py'),
             data / 'manual-rules-20261211.json']
    files += [repo / name for name in (
        'AIGateway.CSS/Codebooks/css-codes.imported.json',
        'AIGateway.CSS/appsettings.Gemma4_December2026.json',
        'AIGateway.CSS/Services/PromptBuilder.cs',
        'AIGateway.CSS/Services/CssCustomerRules20261030.cs',
        'AIGateway.CSS/Services/CssCustomerRules20261211.cs',
        'AIGateway.CSS/Services/CssCodeCandidateRetriever.cs',
        'AIGateway.CSS/Services/CssCandidateKnowledgeBase.cs',
        'AIGateway.CSS/Services/CssCandidateResponseParser.cs',
        'AIGateway.CSS/Services/LmStudioService.cs',
        'AIGateway.CSS/appsettings.json',
    )]
    # Logical identifiers, not absolute paths: moving the repository changes no version.
    manifest = dict(revision=runner.REVISION, profile=runner.PROFILE,
                    files={str(i) + ':' + p.name: css.file_sha256(p) for i, p in enumerate(files)})
    return hashlib.sha256(css.json_text(manifest).encode('utf-8')).hexdigest(), manifest


def open_register(data):
    db = sqlite3.connect(data / 'delivery-register.sqlite3')
    db.row_factory = sqlite3.Row
    db.executescript('''
        CREATE TABLE IF NOT EXISTS files (
            digest TEXT NOT NULL, version TEXT NOT NULL, name TEXT NOT NULL,
            source TEXT NOT NULL, run_name TEXT NOT NULL UNIQUE,
            state TEXT NOT NULL, output TEXT, output_digest TEXT, internal_output TEXT,
            completed_at TEXT, PRIMARY KEY(digest,version)
        );
        CREATE TABLE IF NOT EXISTS result_cache (
            version TEXT NOT NULL, prompt TEXT NOT NULL,
            intnr INTEGER NOT NULL, month INTEGER NOT NULL, variable TEXT NOT NULL,
            score INTEGER NOT NULL, text TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY(version,prompt,intnr,month,variable,score,text)
        );
    ''')
    return db


def publish(source, target, digest):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if css.file_sha256(target) != digest:
            raise ValueError(f'Vorhandene Ausgabedatei wurde verändert; kein Überschreiben: {target}')
        return
    if not source.is_file() or css.file_sha256(source) != digest:
        raise ValueError(f'Geprüfte interne SAV-Ausgabe fehlt oder wurde verändert: {source}')
    temporary = target.parent / ('.css-copy-' + uuid.uuid4().hex + '.part')
    try:
        shutil.copyfile(source, temporary)
        if css.file_sha256(temporary) != digest:
            raise ValueError('Prüfsumme der bereitgestellten SAV stimmt nicht')
        # Windows rename refuses an existing target; never replace a customer file.
        temporary.rename(target)
    finally:
        temporary.unlink(missing_ok=True)


def reuse_results(register, db, version, prompt):
    reused = 0
    with db:
        for row in db.execute('SELECT * FROM answers WHERE result IS NULL').fetchall():
            cached = register.execute('''SELECT result FROM result_cache
                WHERE version=? AND prompt=? AND intnr=? AND month=? AND variable=? AND score=? AND text=?''',
                (version, prompt, row['intnr'], row['month'], row['source_variable'], row['score'], row['text'])).fetchone()
            if cached:
                result = json.loads(cached['result'])
                css.check_result(result)
                if result['codes'] and result['review'] is False:
                    db.execute('UPDATE answers SET result=? WHERE id=? AND result IS NULL', (cached['result'], row['id']))
                    reused += 1
    print(f'{reused} unveränderte Aussagen aus abgeschlossenen Lieferungen derselben Verarbeitungsversion übernommen.', flush=True)
    return reused


def remember_results(register, db, version, prompt):
    for row in db.execute('SELECT * FROM answers WHERE result IS NOT NULL'):
        result = json.loads(row['result'])
        if result['codes'] and result['review'] is False:
            register.execute('INSERT OR IGNORE INTO result_cache VALUES (?,?,?,?,?,?,?,?)',
                (version, prompt, row['intnr'], row['month'], row['source_variable'], row['score'], row['text'], row['result']))


def process(args):
    args.data.mkdir(parents=True, exist_ok=True)
    args.input.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    version, version_manifest = processing_version(args.data)
    sources = sorted(args.input.glob('*.sav'))
    if not sources:
        print(f'Keine SAV-Datei vorhanden. Neue Originaldatei hier ablegen: {args.input}')
        return
    # One delivery orchestrator at a time, including publication and cache commits.
    with css.locked(args.data), closing(open_register(args.data)) as register:
        session = None
        for source in sources:
            digest = css.file_sha256(source)
            entry = register.execute('SELECT * FROM files WHERE digest=? AND version=?', (digest, version)).fetchone()
            if entry is not None and entry['state'] == 'completed':
                # Restore a deleted publication from the verified internal export without recoding.
                target = args.output / Path(entry['output']).name
                publish(Path(entry['internal_output']), target, entry['output_digest'])
                print(f'Bereits verarbeitet, auch bei anderem Dateinamen: {source.name}\nSPSS-Datei: {target}', flush=True)
                continue
            if entry is None:
                previous = register.execute('SELECT 1 FROM files WHERE name=? LIMIT 1', (source.name,)).fetchone()
                if previous:
                    print(f'Neue/geänderte Lieferung oder Verarbeitungsversion erkannt: {source.name}', flush=True)
                run_name = f'CSS-{runner.REVISION.replace("-", "")}-{digest[:12]}-{version[:12]}'
                with register:
                    register.execute('INSERT INTO files(digest,version,name,source,run_name,state) VALUES (?,?,?,?,?,?)',
                                     (digest, version, source.name, str(source.resolve()), run_name, 'pending'))
                entry = register.execute('SELECT * FROM files WHERE digest=? AND version=?', (digest, version)).fetchone()
            root = args.data / 'Runs' / entry['run_name']
            root.mkdir(parents=True, exist_ok=True)
            (root / 'Logs').mkdir(exist_ok=True)
            (root / 'Delivery').mkdir(exist_ok=True)
            delivery = root / 'Delivery' / entry['name']
            snapshot(source, delivery, digest)
            (root / 'processing-version.json').write_text(json.dumps(version_manifest, ensure_ascii=False, indent=2), encoding='utf-8')
            logpath = root / 'Logs' / (datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:6] + '.log')
            with css.locked(root), closing(css.open_db(root)) as db, logpath.open('w', encoding='utf-8') as log:
                with redirect_stdout(RunOutput(sys.stdout, log)), redirect_stderr(RunOutput(sys.stderr, log)):
                    try:
                        print(f'Lieferung: {source}\nSHA-256: {digest}\nArbeitsordner: {root}', flush=True)
                        rules = runner.prepare(db, args.data, root, sources=[delivery])
                        if args.prepare_only:
                            print('Lieferung kopiert und Import geprüft. Noch keine Kodierung oder externe Ausgabe.')
                            continue
                        if session is None:
                            checks = args.data / 'Runs' / runner.RUN_NAME
                            checks.mkdir(parents=True, exist_ok=True)
                            session = runner.acceptance(checks, args.gateway)
                        preview, call = session
                        prompt = preview['systemPromptSha256']
                        css.remember(db, 'gateway prompt', prompt)
                        reuse_results(register, db, version, prompt)
                        try:
                            css.process_inbox(db, root, args.gateway, rules, None, prompt_key=True,
                                required_feedback_revision=runner.REVISION, expected_profile=runner.PROFILE, gateway_call=call)
                        finally:
                            summary = runner.quality_report(db, root)
                        if summary['completed'] != summary['total']:
                            raise ValueError('Offene Kodierungen vorhanden; keine Bereitstellung im Output')
                        internal = root / 'Outbox' / (delivery.stem + ' - CSS kodiert.sav')
                        output_digest = css.file_sha256(internal)
                        target = args.output / f'{delivery.stem} - CSS kodiert - {root.name}.sav'
                        publish(internal, target, output_digest)
                        with register:
                            remember_results(register, db, version, prompt)
                            register.execute('''UPDATE files SET state='completed',output=?,output_digest=?,internal_output=?,completed_at=?
                                WHERE digest=? AND version=?''', (str(target.resolve()), output_digest, str(internal.resolve()),
                                datetime.now().isoformat(timespec='seconds'), digest, version))
                        print(f'Fertig bereitgestellt: {target}\nFachlich prüfen: {summary["reviewOrMissing"]} Fälle. Details: {root / "quality-report.json"}', flush=True)
                    except Exception:
                        traceback.print_exc()
                        raise SystemExit(f'Lieferung unterbrochen. Derselbe Batch setzt gespeicherte Ergebnisse fort. Protokoll: {logpath}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('D:/AI/Data/CSS'))
    parser.add_argument('--input', type=Path, default=Path('C:/Coding/CSS/Input'))
    parser.add_argument('--output', type=Path, default=Path('C:/Coding/CSS/Output'))
    parser.add_argument('--gateway', default='http://127.0.0.1:5000/api')
    parser.add_argument('--prepare-only', action='store_true')
    process(parser.parse_args())
