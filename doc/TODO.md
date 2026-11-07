# TODO

## Next phase: Mac and Windows

- Test the existing `ImageGrab` paths and Tk overlay on both.
- Monitor lists: `list_monitors` returns one whole-screen monitor outside X11.
- Image clipboard for `search`: `copy_image` handles X11 and Wayland only.
- Packaging. The old Arch and AppImage files are in `legacy/` and still point at the GTK script.
- Test on a real Wayland desktop. That path is ported, but this was built on X11.

## AI features, referencing Squigit

Paths are in [squigit-org/squigit](https://github.com/squigit-org/squigit), Apache-2.0, checked at commit `39a6aa9`.

- **Ask about a selection:** threaded conversation with images, `crates/squigit-brain/src/service.rs` and `provider/conversation.rs`.
- **Context:** system prompts and context building, `crates/squigit-brain/src/context/builder.rs`.
- **Web search from a selection:** `crates/squigit-brain/src/provider/web.rs`.
- **Image briefs and titles:** `provider/summaries.rs` and `provider/titles.rs`.
- **OCR cache per image:** `crates/squigit-storage/src/threads/ocr.rs`.
- **Hash-keyed image store:** `crates/squigit-storage/src/cas/mod.rs`.
- **Translate from OCR text:** `translate_url` in `squigit-rs/src/thread.rs`.

## OCR

- **PaddleOCR:** likely better than Tesseract on photos, at the cost of a heavy Python runtime. Squigit runs it as a sidecar with models from about 16 to 83 MB, see `squigit-ocr/`.
- **More tracking formats:** only UPS numbers get check-digit repair. FedEx and USPS have their own check digits.

## From the old GTK version

`legacy/circle-to-search.py` has these, not yet ported:

- live overlay on a running desktop
- region translation through local Ollama
- snapping selections to edges
- feathered crop edges and output format choices
