# Third-party notices

Pixelscroll uses third-party software and downloadable runtime components. Check the applicable upstream license before redistributing any component or binary with a modified Pixelscroll package.

| Component | Source | License / note |
|---|---|---|
| uv 0.13.8 | Astral | MIT; downloaded at first run and SHA-256 verified |
| CPython 3.11 | Astral python-build-standalone via uv | Python Software Foundation license and bundled notices; installed locally |
| Kokoro 0.9.4 | Hexgrad / PyPI | Apache License 2.0 |
| Misaki and English G2P dependencies | Hexgrad / PyPI | Apache-2.0 for Misaki; includes phonemizer-fork and espeakng-loader |\n| eSpeak NG shared library and voice data | eSpeak NG via espeakng-loader wheel | GPL-3.0-or-later; installed inside the managed narration environment rather than as a system-wide MSI |
| PyTorch CPU | PyTorch | BSD-style license and bundled third-party notices |
| Microsoft Edge WebView2 Evergreen Runtime | Microsoft | Proprietary Microsoft runtime; installed per-user when missing and updated through Microsoft's Evergreen channel |
| FFmpeg Essentials | Gyan Doshi Windows build | GPLv3 build containing libass and libx264; downloaded to the user's machine and SHA-256 verified |
| Hugging Face model and voice assets | Hugging Face Hub / model publisher | Kokoro-82M model card states Apache-2.0; retain model-card/license attribution |

The first-run downloader does not bundle these large runtime components inside the Pixelscroll installer. It retrieves them directly from their respective upstream distribution locations to the user's local data directory. The exact installed package versions are recorded in `Runtime/runtime-manifest.json`.

This file is a practical inventory, not legal advice. A public/commercial redistribution of a bundled Windows package requires a full license and notice audit for the exact dependency lockfile and FFmpeg build.
