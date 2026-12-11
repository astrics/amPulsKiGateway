"""Delivery deduplication, changed inputs, result reuse and publication recovery."""
from contextlib import closing
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import pandas as pd
import pyreadstat

import css_local as css
import process_deliveries as deliveries
import test_december


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        test_december.DecemberTests.setUp(self)
        self.args = SimpleNamespace(data=self.data, input=self.delivery, output=self.data / 'Output',
                                    gateway='unused', prepare_only=False)
        self.preview = {'systemPromptSha256': 'checked-test-prompt'}
        self.accept = patch.object(deliveries.runner, 'acceptance', return_value=(self.preview, object()))
        self.preflight = patch.object(css, 'check_preflight', return_value=self.preview)
        self.accept_mock = self.accept.start(); self.addCleanup(self.accept.stop)
        self.preflight.start(); self.addCleanup(self.preflight.stop)

    def completed(self):
        with closing(deliveries.open_register(self.data)) as db:
            return [dict(x) for x in db.execute("SELECT * FROM files WHERE state='completed'")]

    def test_delivery_rename_and_missing_output(self):
        deliveries.process(self.args)
        entry = self.completed()[0]
        output = Path(entry['output'])
        original_digest = css.file_sha256(output)
        shutil.copyfile(self.source, self.delivery / 'Anderer Name.sav')
        output.unlink()
        with patch.object(deliveries.runner, 'acceptance', side_effect=AssertionError('No gateway for completed delivery')):
            deliveries.process(self.args)
        self.assertEqual(len(self.completed()), 1)
        self.assertEqual(css.file_sha256(output), original_digest)
        self.assertEqual(len(list(self.args.output.glob('*.sav'))), 1)

    def test_changed_delivery_reuses_only_identical_answers(self):
        deliveries.process(self.args)
        frame, _ = pyreadstat.read_sav(self.source)
        extra = pd.DataFrame({'INTNR': [7], 'Monat': [202701], 'F05_2025': [9],
            'F06_2025': ['Abwicklung, Auszahlung'], 'Original': ['new quarter']})
        pyreadstat.write_sav(pd.concat([frame, extra], ignore_index=True), self.source)
        with patch.object(css, 'manual_result', wraps=css.manual_result) as manual:
            deliveries.process(self.args)
        self.assertEqual(len(self.completed()), 2)
        self.assertEqual(manual.call_count, 1)  # Only the new statement is classified.
        self.assertEqual(len(list(self.args.output.glob('*.sav'))), 2)
        latest = self.completed()[-1]
        with closing(css.open_db(self.data / 'Runs' / latest['run_name'])) as db:
            self.assertEqual(tuple(db.execute('SELECT COUNT(*),COUNT(result) FROM answers').fetchone()), (4, 4))

    def test_altered_external_output_is_not_overwritten(self):
        deliveries.process(self.args)
        output = Path(self.completed()[0]['output'])
        output.write_bytes(b'externally modified')
        with self.assertRaisesRegex(ValueError, 'kein Überschreiben'):
            deliveries.process(self.args)
        self.assertEqual(output.read_bytes(), b'externally modified')

    def test_version_change_does_not_skip_file_or_reuse_old_results(self):
        deliveries.process(self.args)
        version, manifest = deliveries.processing_version(self.data)
        with patch.object(deliveries, 'processing_version', return_value=('f' * 64, manifest)), \
             patch.object(css, 'manual_result', wraps=css.manual_result) as manual:
            deliveries.process(self.args)
        self.assertEqual(len(self.completed()), 2)
        self.assertEqual(manual.call_count, 3)

    def test_prepare_only_never_publishes(self):
        self.args.prepare_only = True
        deliveries.process(self.args)
        self.assertFalse(self.completed())
        self.assertFalse(list(self.args.output.glob('*.sav')))
        self.accept_mock.assert_not_called()

    def test_interrupted_publication_resumes_without_recoding(self):
        with patch.object(deliveries, 'publish', side_effect=OSError('Output temporarily unavailable')):
            with self.assertRaises(SystemExit):
                deliveries.process(self.args)
        self.assertFalse(self.completed())
        with patch.object(css, 'manual_result', wraps=css.manual_result) as manual:
            deliveries.process(self.args)
        self.assertEqual(len(self.completed()), 1)
        manual.assert_not_called()
