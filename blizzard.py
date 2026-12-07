"""Minimal Battle.net Game Data API client."""
import time

import requests


class Blizzard:
    def __init__(self, client_id, client_secret, region):
        self.client_id, self.client_secret = client_id, client_secret
        self.base = f"https://{region}.api.blizzard.com"
        self.s = requests.Session()
        self._token, self._expires = None, 0.0

    def _auth(self):
        if time.time() > self._expires - 60:
            r = self.s.post(
                "https://oauth.battle.net/token",
                auth=(self.client_id, self.client_secret),
                data={"grant_type": "client_credentials"},
                timeout=30,
            )
            r.raise_for_status()
            j = r.json()
            self._token, self._expires = j["access_token"], time.time() + j["expires_in"]
        return self._token

    def get(self, path, namespace, headers=None, **params):
        """Returns (json, headers), or (None, headers) on 304 Not Modified."""
        params["namespace"] = namespace
        h = {"Authorization": f"Bearer {self._auth()}", **(headers or {})}
        r = self.s.get(self.base + path, params=params, headers=h, timeout=180)
        if r.status_code == 304:
            return None, r.headers
        r.raise_for_status()
        return r.json(), r.headers
