"""Apply the documented coding of the single blocked production answer."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import css_local as css

EXPECTED = (925120459, 202512, 'F06_2025', 10,
            'Schnelle Abwicklung der Abrechnungen, Preis-\\Leistung')
RESULT = {'codes': {'6': 'Positiv', '19': 'Positiv'}, 'review': False,
          'manualCorrection': 'CSS-20261204-5696',
          'reason': 'Code 19: schnelle Leistungsabrechnung; Code 6: Preis/Leistung, Zufriedenheit 10/10 gemäß bestätigter KUZU-Regel.'}


def correct(root, row_id=5696):
    database = root / 'css.sqlite3'
    if not database.is_file():
        raise ValueError(f'CSS-Laufdatenbank fehlt: {database}')
    with css.locked(root), closing(sqlite3.connect(database)) as db:
        row = db.execute('SELECT intnr,month,source_variable,score,text,result FROM answers WHERE id=?', (row_id,)).fetchone()
        if row is None or row[:5] != EXPECTED:
            raise ValueError('Statement differs from reviewed case; no correction applied')
        if row[5] is not None and json.loads(row[5]) != RESULT:
            raise ValueError('Statement already has a different result; no overwrite')
        result = css.check_result(RESULT)
        if row[5] is None:
            backup = root / f'css-before-{row_id}-correction.sqlite3'
            if not backup.exists():
                with closing(sqlite3.connect(backup)) as target:
                    db.backup(target)
        with db:
            db.execute('BEGIN IMMEDIATE')
            before = list(db.execute('SELECT id,result FROM answers WHERE id<>? ORDER BY id', (row_id,)))
            db.execute('UPDATE answers SET result=? WHERE id=? AND result IS NULL', (result, row_id))
            audit = {'statement': [row_id, *EXPECTED], 'previousResult': None, 'result': RESULT,
                     'recordedAt': datetime.now().isoformat(timespec='seconds')}
            db.execute('INSERT OR IGNORE INTO settings(name,value) VALUES (?,?)',
                       (f'manual correction CSS-20261204-{row_id}', css.json_text(audit)))
            if before != list(db.execute('SELECT id,result FROM answers WHERE id<>? ORDER BY id', (row_id,))):
                raise ValueError('Unexpected changes to other answers')
        print('Einzelkorrektur gespeichert; alle anderen Ergebnisse unverändert.')
        print('Bestand / kodiert:', db.execute('SELECT COUNT(*),COUNT(result) FROM answers').fetchone())
        launcher = 'Start-Gesamtlauf.cmd' if row_id == 5696 else 'Start-Verarbeitung.cmd'
        print(f'Jetzt {launcher} starten, um die geprüften SAV-Dateien auszugeben.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('D:/AI/Data/CSS/Runs/CSS-20261201'))
    parser.add_argument('--row-id', type=int, choices=(5696, 5253), default=5696)
    args = parser.parse_args()
    correct(args.root, args.row_id)
