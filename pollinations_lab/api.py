"""Gen API calls for the lab: still frames via the free flux model."""

import urllib.error
import urllib.request

GEN = "https://gen.pollinations.ai"


def gen_image(prompt, token, width, height, seed):
    """Fetch one generated image. Returns (bytes, content_type) or raises."""
    import urllib.parse

    url = (
        f"{GEN}/image/{urllib.parse.quote(prompt, safe='')}"
        f"?model=flux&width={width}&height={height}&nologo=true&seed={seed}"
    )
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "image/*"})
    with urllib.request.urlopen(req, timeout=180) as res:
        return res.read(), res.headers.get("Content-Type", "image/jpeg")


def server_message(err):
    """Pull the human message out of a gen API error response, if any."""
    try:
        import json as _json

        data = _json.loads(err.read().decode("utf-8", "replace"))
        return data.get("error", {}).get("message", "")
    except Exception:
        return ""
