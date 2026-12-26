"""The Gunicorn supervisor must never claim readiness before HTTP is live."""
import unittest
from unittest import mock

import requests

from wifiyar import web_supervisor


class WebSupervisorTests(unittest.TestCase):
    def test_liveness_requires_http_200(self):
        with mock.patch.object(web_supervisor.requests, "get") as get:
            get.return_value.status_code = 200
            self.assertTrue(web_supervisor._is_live())
            get.assert_called_once_with(
                web_supervisor.HEALTH_URL,
                timeout=web_supervisor.PROBE_TIMEOUT_S,
                allow_redirects=False,
            )
            get.return_value.status_code = 503
            self.assertFalse(web_supervisor._is_live())

    def test_connection_errors_are_unhealthy_not_fatal(self):
        with mock.patch.object(
            web_supervisor.requests, "get", side_effect=requests.ConnectionError("offline")
        ):
            self.assertFalse(web_supervisor._is_live())

    def test_gunicorn_exit_is_propagated_to_systemd(self):
        child = mock.Mock()
        child.poll.return_value = 7
        with mock.patch.object(web_supervisor.subprocess, "Popen", return_value=child):
            with mock.patch.object(web_supervisor, "notify") as notify:
                self.assertEqual(web_supervisor.run(), 7)
        notify.assert_not_called()

    def test_readiness_is_sent_only_after_liveness_succeeds(self):
        child = mock.Mock()
        child.poll.side_effect = [None, 0, 0]
        with mock.patch.object(web_supervisor.subprocess, "Popen", return_value=child):
            with mock.patch.object(web_supervisor, "_is_live", return_value=True):
                with mock.patch.object(web_supervisor, "notify") as notify:
                    self.assertEqual(web_supervisor.run(), 0)
        notify.assert_any_call("READY=1\\nWATCHDOG=1\\nSTATUS=WifiYar web/API ready")


if __name__ == "__main__":
    unittest.main()
