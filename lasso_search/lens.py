"""Google Lens links."""

from urllib.parse import urlencode

LENS_HOME = "https://lens.google.com/"


def lens_url(image_url: str) -> str:
    """Opens Lens on a public image. The query values follow Squigit's Lens link."""
    query = {"url": image_url, "ep": "subb", "re": "df", "s": "4", "hl": "en", "gl": "US"}
    return f"{LENS_HOME}uploadbyurl?{urlencode(query)}"
