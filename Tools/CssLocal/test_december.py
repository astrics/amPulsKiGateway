"""Offline regression checks for the fresh December delivery workflow."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
import pyreadstat
import css_local as css
import run_december as runner


class DecemberTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='.test-', dir=Path(__file__).parent)
        self.addCleanup(self.temporary.cleanup)
        self.data = Path(self.temporary.name)
        self.root = self.data / 'Runs' / runner.RUN_NAME
        self.root.mkdir(parents=True)
        self.delivery = self.data / 'Deliveries' / runner.RUN_NAME / 'Inbox'
        self.delivery.mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name('rules') / 'manual-rules-20261211.json', self.data / 'manual-rules-20261211.json')
        self.source = self.delivery / 'Gesamtdaten.sav'
        pyreadstat.write_sav(pd.DataFrame({
            'INTNR': [1, 2, 1, 1], 'Monat': [202610, 202612, 202610, 202612],
            'F05_2025': [9, 8, 9, 9],
            'F06_2025': ['gute Kommunikation', 'App und Auszahlungen', 'gute Kommunikation', 'Pour l’instant rien à redire'],
            'Original': ['a', 'b', 'c', 'd'],
        }), self.source)

    def test_duplicates_months_export_and_restart(self):
        with closing(css.open_db(self.root)) as db:
            rules_path = runner.prepare(db, self.data, self.root)
            self.assertEqual(tuple(db.execute('SELECT COUNT(*),COUNT(result) FROM answers').fetchone()), (3, 0))
            rules = json.loads(rules_path.read_text(encoding='utf-8'))
            for row in db.execute('SELECT * FROM answers').fetchall():
                result = css.manual_result(rules, row)
                self.assertIsNotNone(result)
                with db:
                    db.execute('UPDATE answers SET result=? WHERE id=?', (css.check_result(result), row['id']))
            with patch.object(css, 'gateway_client', side_effect=AssertionError('No model required')):
                css.process_inbox(db, self.root, 'unused', rules_path, None)
                runner.prepare(db, self.data, self.root)
                css.process_inbox(db, self.root, 'unused', rules_path, None)
            output, _ = pyreadstat.read_sav(self.root / 'Outbox/Gesamtdaten - CSS kodiert.sav')
            self.assertEqual(len(output), 4)
            self.assertEqual(list(output.CSS_C37), [0, 1, 0, 0])
            self.assertEqual(list(output.CSS_C35), [0, 0, 0, 1])
            self.assertTrue((output.CSS_STATUS == 1).all())
            self.assertTrue((self.root / '_done/Gesamtdaten.sav').is_file())
            self.assertEqual(runner.quality_report(db, self.root)['reviewOrMissing'], 0)
            with self.source.open('ab') as stream:
                stream.write(b'changed')
            with self.assertRaisesRegex(ValueError, 'differs'):
                runner.prepare(db, self.data, self.root)
            self.assertEqual(tuple(db.execute('SELECT COUNT(*),COUNT(result) FROM answers').fetchone()), (3, 3))

    def test_conflicting_import_rolls_back(self):
        with closing(css.open_db(self.root)) as db:
            runner.prepare(db, self.data, self.root)
            before = list(map(tuple, db.execute('SELECT * FROM answers')))
            conflict = self.delivery / 'Konflikt.sav'
            pyreadstat.write_sav(pd.DataFrame({'INTNR': [99, 1], 'Monat': [202612, 202610],
                'F05_2025': [8, 9], 'F06_2025': ['neue Aussage', 'abweichender Text']}), conflict)
            with self.assertRaises(ValueError):
                css.import_data(db, [conflict], None)
            self.assertEqual(list(map(tuple, db.execute('SELECT * FROM answers'))), before)

    def test_old_profile_is_rejected_before_model(self):
        with self.assertRaises(ValueError):
            css.check_preflight(lambda path, body: dict(css.PROFILE), runner.REVISION, runner.PROFILE)

    def test_empty_model_result_always_requires_review(self):
        self.assertTrue(css.compact_result(dict(codeMatches=[], keywords=[], needsReview=False))['review'])

    def test_failed_acceptance_blocks_start(self):
        with patch.object(css, 'gateway_client', return_value=object()), \
             patch.object(css, 'check_preflight', return_value={'systemPromptSha256': 'test'}), \
             patch.object(css, 'gateway_result', return_value={'codes': {}, 'review': True}):
            with self.assertRaisesRegex(ValueError, 'Abnahme nicht bestanden'):
                runner.acceptance(self.root, 'unused')
        self.assertFalse(json.loads((self.root / 'gateway-acceptance.json').read_text(encoding='utf-8'))['passed'])


if __name__ == '__main__':
    unittest.main()
