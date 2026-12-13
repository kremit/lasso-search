"""Google Lens links and the page that posts an image to it."""

import base64
import os
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from .paths import cache_dir

LENS_HOME = "https://lens.google.com/"
LENS_POST = f"{LENS_HOME}v3/upload"

POST_PAGE = """<!doctype html>
<meta charset="utf-8">
<title>Sending to Google Lens</title>
<p>Sending the selection to Google Lens...</p>
<form method="post" enctype="multipart/form-data" action="{action}"><input type="file" name="encoded_image" hidden></form>
<script>
const bytes = Uint8Array.from(atob("{data}"), c => c.charCodeAt(0));
const files = new DataTransfer();
files.items.add(new File([bytes], "selection.png", {{type: "image/png"}}));
const form = document.forms[0];
form.elements.encoded_image.files = files.files;
form.submit();
</script>
"""


def lens_url(image_url: str) -> str:
    """Opens Lens on a public image. The query values follow Squigit's Lens link."""
    query = {"url": image_url, "ep": "subb", "re": "df", "s": "4", "hl": "en", "gl": "US"}
    return f"{LENS_HOME}uploadbyurl?{urlencode(query)}"


def write_post_page(png: Path) -> Path:
    """A local page that posts the image to Lens from the browser, so no public host is needed."""
    # the crop- prefix lets purge_old_crops remove it
    fd, name = tempfile.mkstemp(prefix="crop-lens-", suffix=".html", dir=cache_dir())
    with os.fdopen(fd, "w", encoding="utf-8") as page:
        page.write(POST_PAGE.format(action=LENS_POST, data=base64.b64encode(png.read_bytes()).decode()))
    return Path(name)
