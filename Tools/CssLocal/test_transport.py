"""Transport recovery must not submit an uncertain coding request twice."""
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import css_local as css


class TransportRecoveryTests(unittest.TestCase):
    def test_reset_recovers_saved_result_without_second_post(self):
        posts, reads = [], []
        row = dict(id=1, intnr=123, month=202610, text="Test", score=8)

        def call(path, body=None):
            if body is not None:
                posts.append(path)
                raise ConnectionResetError(10054, "Connection reset")
            reads.append(path)
            if len(reads) <= 2:
                raise HTTPError(path, 404, "Not found", {}, None)
            return dict(statementId=css.GATEWAY_ID_BASE + 1, projectId=13,
                        dashboard="test", text="Test", status="completed")

        with patch.object(css.time, "sleep"), patch.object(css, "compact_result", return_value={"codes": {"6": "Positiv"}}):
            self.assertEqual(css.gateway_result(call, row, "test"), {"codes": {"6": "Positiv"}})
        self.assertEqual(posts, ["/analysis/analyze"])

    def test_permanent_outage_stops(self):
        with patch.object(css.time, "sleep"), self.assertRaisesRegex(ConnectionError, "css.sqlite3 nicht löschen"):
            css.recover_saved_result(lambda: (_ for _ in ()).throw(ConnectionResetError()), "Test")

    def test_authentication_error_is_not_retried(self):
        with patch.object(css.time, "sleep") as sleep, self.assertRaises(HTTPError):
            css.recover_saved_result(lambda: (_ for _ in ()).throw(HTTPError("test", 401, "Unauthorized", {}, None)), "Test")
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
