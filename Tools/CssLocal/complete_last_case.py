"""Apply the documented coding of the single blocked production answer."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import css_local as css

EXPECTED = (5696, 925120459, 202512, 'F06_2025', 10,
            'Schnelle Abwicklung der Abrechnungen, Preis-\\Leistung')
RESULT = {'codes': {'6': 'Positiv', '19': 'Positiv'}, 'review': False,
          'manualCorrection': 'CSS-20261204-5696',
          'reason': 'Code 19: schnelle Leistungsabrechnung; Code 6: Preis/Leistung, Zufriedenheit 10/10 gemäß bestätigter KUZU-Regel.'}


def correct(root):
    with css.locked(root), closing(sqlite3.connect(root / 'css.sqlite3')) as db:
        backup = root / 'css-before-5696-correction.sqlite3'
        if not backup.exists():
            with closing(sqlite3.connect(backup)) as target:
                db.backup(target)
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT id,intnr,month,source_variable,score,text,result FROM answers WHERE id=5696').fetchone()
            if row is None or row[:6] != EXPECTED:
                raise ValueError('Statement differs from reviewed case; no correction applied')
            if row[6] is not None and json.loads(row[6]) != RESULT:
                raise ValueError('Statement already has a different result; no overwrite')
            before = list(db.execute('SELECT id,result FROM answers WHERE id<>5696 ORDER BY id'))
            db.execute('UPDATE answers SET result=? WHERE id=5696 AND result IS NULL', (css.json_text(RESULT),))
            audit = {'statement': list(EXPECTED), 'previousResult': None, 'result': RESULT,
                     'recordedAt': datetime.now().isoformat(timespec='seconds')}
            db.execute('INSERT OR IGNORE INTO settings(name,value) VALUES (?,?)',
                       ('manual correction CSS-20261204-5696', css.json_text(audit)))
            if before != list(db.execute('SELECT id,result FROM answers WHERE id<>5696 ORDER BY id')):
                raise ValueError('Unexpected changes to other answers')
        print('Einzelkorrektur gespeichert; alle anderen Ergebnisse unverändert.')
        print('Bestand / kodiert:', db.execute('SELECT COUNT(*),COUNT(result) FROM answers').fetchone())
        print('Jetzt Start-Gesamtlauf.cmd starten, um die geprüften SAV-Dateien auszugeben.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('D:/AI/Data/CSS/Runs/CSS-20261201'))
    correct(parser.parse_args().root)
