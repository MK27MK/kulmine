import io
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from reminders.gateway import Gateway, GatewayError
from reminders.settings import SmsSettings

SETTINGS = SmsSettings("https://sms.test/messages", "FisioLario", 1)


def refusal(code, reason=b"queue full"):
    return urllib.error.HTTPError(SETTINGS.url, code, "", {}, io.BytesIO(reason))


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.pauses = []
        self.gateway = Gateway(SETTINGS, log=lambda message: None, pause=self.pauses.append)

    def test_tries_again_when_the_queue_is_full(self):
        with patch("urllib.request.urlopen", side_effect=[refusal(503), MagicMock()]) as urlopen:
            self.gateway.send("+39 333 555 0101", "hello")
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(self.pauses, [2])

    def test_gives_up_after_three(self):
        with patch("urllib.request.urlopen", side_effect=[refusal(503) for _ in range(3)]), self.assertRaises(GatewayError):
            self.gateway.send("+39 333 555 0101", "hello")

    def test_tries_again_after_a_timeout(self):
        with patch("urllib.request.urlopen", side_effect=[TimeoutError, MagicMock()]) as urlopen:
            self.gateway.send("+39 333 555 0101", "hello")
        self.assertEqual(urlopen.call_count, 2)

    def test_reports_the_reason(self):
        with patch("urllib.request.urlopen", side_effect=refusal(422, b"invalid number")):
            with self.assertRaisesRegex(GatewayError, "422 invalid number"):
                self.gateway.send("+39 33", "hello")


if __name__ == "__main__":
    unittest.main()
