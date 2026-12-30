"""The SMS provider."""
import json
import time
import urllib.error
import urllib.request

MAX_ATTEMPTS = 3
PAUSE_SECONDS = 2


class GatewayError(Exception):
    """The provider refused the message."""


class Gateway:
    def __init__(self, settings, log=print, pause=time.sleep):
        self.settings = settings
        self.log = log
        self.pause = pause

    def send(self, phone, text):
        body = json.dumps({"from": self.settings.sender, "to": phone.replace(" ", ""), "text": text}).encode()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            request = urllib.request.Request(self.settings.url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=self.settings.timeout_seconds):
                    return
            except urllib.error.HTTPError as error:
                if error.code != 503:
                    raise GatewayError(f"{error.code} {error.read().decode(errors='replace')}") from error
                problem = "busy"
            except TimeoutError:
                problem = "slow"
            self.log(f"provider {problem}, attempt {attempt} of {MAX_ATTEMPTS}")
            self.pause(PAUSE_SECONDS * attempt)
        raise GatewayError(f"provider {problem}, gave up")
