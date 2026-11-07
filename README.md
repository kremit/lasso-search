# lasso-search

Circle part of your screen or an image, then get its text or look it up with Google Lens.

Forked from [jaslrobinson/circle-to-search](https://github.com/jaslrobinson/circle-to-search) and rebuilt as a small Python package around tkinter and Pillow. The original GTK script is in `legacy/`.

## Install

```bash
pip install --user -e .
```

You need Python 3.10+ with tkinter, and these optional programs:

| Program | Used for |
|---|---|
| `tesseract` | reading text |
| `zbarimg` | reading QR codes and barcodes |
| `xclip` on X11, `wl-copy` on Wayland | the clipboard |
| `grim`, `spectacle` or GNOME Shell | screen capture on Wayland |

X11 is tested. Wayland is ported but untested, and Mac and Windows are the next phase, see `doc/TODO.md`.

## Use

```bash
lasso scan                # capture the screen, circle something, copy its text
lasso scan receipt.png    # the same on an image file
lasso scan --monitor 1    # capture one monitor, counted from 0
lasso search              # circle something and paste it into Google Lens
lasso search --upload     # open Lens directly through a public upload
```

Drag to draw freehand. Hold Ctrl for a rectangle or Ctrl+Shift for an ellipse. Esc or right click cancels.

`scan` copies what it reads. If you circle one line with a UPS tracking number, it copies just the number. Tesseract usually misreads `1Z` as `12`, so `lasso` corrects a number only when its check digit proves the correction, and retries other image preparations until one does.

## Privacy

Nothing leaves your machine unless you pass `--upload`. Without it, `search` copies the crop to your clipboard and opens Lens for you to paste.

`--upload` sends the crop to [imagepaste.org](https://imagepaste.org). The result is a public link anyone with the URL can open for **7 days**, and it can't be deleted or shortened from here. Don't use it on anything sensitive. imagepaste.org has no published API, so this uses the same call as its web page and could stop working. An identical image reuses its existing link.

## Output

`lasso` prints one JSON object:

`action, source, image, selection, text, tracking, confidence, codes, copied, host_url, lens_url, expires_at, error`

`image` is the crop, kept in `~/.cache/lasso-search/` for 24 hours.

Exit codes: 0 ok, 2 cancelled, 3 no text found, 4 missing tool, 5 error, 64 usage.

## Tests

```bash
python -m unittest discover -s tests -t .
tests/smoke_overlay.sh   # moves your real mouse, X11 only
```
