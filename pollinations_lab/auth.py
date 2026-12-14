"""Pollinations sign-in for Blender: RFC 8628 device flow.

Opens the user's browser at enter.pollinations.ai, the user approves, and
the lab polls the token endpoint. The token stays in this machine's add-on
preferences and is sent only to gen.pollinations.ai as a Bearer header.
"""

import json
import urllib.error
import urllib.request
import webbrowser

ENTER = "https://enter.pollinations.ai"
# The same public client id the pollinations CLI uses for device sign-in.
CLIENT_ID = "pk_VZF38YW4tQX36SEn"
SCOPE = "generate profile usage keys machines"


def _post_json(url, payload, timeout=15):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def device_start():
    """Start a device-flow sign-in. Returns (user_code, open_url, device_code, interval)."""
    data = _post_json(
        f"{ENTER}/api/device/code",
        {"client_id": CLIENT_ID, "scope": SCOPE},
    )
    url = data.get("verification_uri_complete") or data.get("verification_uri") or f"{ENTER}/device"
    interval = float(data.get("interval") or 5)
    return data["user_code"], url, data["device_code"], interval


def device_poll(device_code):
    """One token poll. Returns ("pending", "") | ("ok", access_token) | ("slow_down", "")."""
    try:
        data = _post_json(
            f"{ENTER}/api/device/token",
            {
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        if err.code == 400 and "authorization_pending" in body:
            return "pending", ""
        if err.code == 400 and "slow_down" in body:
            return "slow_down", ""
        raise
    token = data.get("access_token") or data.get("key") or ""
    if token:
        return "ok", token
    return "pending", ""


def open_browser(url):
    webbrowser.open(url)
