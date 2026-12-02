# Dependency requirements — what the machine is missing, and what needs the owner's word

Author: M. Mihran (owner) · 2 December 2026
Branch: `dev/windows-acceptance-m1-20261201` · Machine `DESKTOP-FBUUEC1`

**Nothing was installed.** This document is the list of what is missing
and what each missing thing costs, so the owner can decide. Every line
that says "install" is a line that needs the owner's approval first.

The whole suite on this machine is **2,888 passed, 54 skipped, 12 subtests
passed, 0 failed**. Every one of the 54 skips was read, and this is what
they are.

---

## 1. The short list

| Dependency | Needed by an existing feature? | Skips it caused | The owner's action |
| --- | --- | --- | --- |
| **FFmpeg + ffprobe** | **Yes** — the video studio's preview and its media verification refuse to work without it | 12 | Install FFmpeg and put `ffmpeg` and `ffprobe` on the PATH |
| **Tesseract OCR** | **Yes** — a scanned PDF with no text layer cannot be read at all | 4 | Install Tesseract |
| **OpenSSL** | **No** — the bridge finds Git's own OpenSSL | 6 → **0** | **Nothing.** The gate was narrower than the capability; fixed |
| **Symbolic links** | **No** — the guard refuses a linked destination either way | 9 | Turn on Windows Developer Mode, or run as administrator |
| **requirements-dev.txt** | **Yes** — the source suite cannot run from the checkout's own `.venv` | 0 (it does not skip; it *cannot start*) | `pip install -r requirements-dev.txt` in the checkout |
| **Azure Speech** | No — it is opt-in and needs the owner's own key | 3 | Nothing, unless the owner wants cloud speech |
| **Docker** | No — the container runner is opt-in | 3 | Nothing, unless the owner wants the container runner |
| **A real Windows output device** | No — the Azure check is opt-in | (part of the 3 above) | Nothing |

---

## 2. FFmpeg and ffprobe — a feature dependency

**This one matters.** It is not a test-only convenience.

* `video_studio/preview.py::media_tools()` raises *"Install FFmpeg with
  ffprobe and add both to PATH, then restart JARVIS."* — the video
  preview and the video editing studio **cannot render or inspect a clip**
  without it.
* `video_studio/verification.py::ffprobe_executable()` raises the same for
  the media verification, so a rendered file cannot be checked.
* The CapCut export verification reads the exported MP4 with ffprobe, so
  the export evidence (duration, streams, decoded content) needs it too.

Twelve checks skipped for this: `tests/test_capcut_export_verification.py`
(6), `tests/test_video_editing_studio.py` (2), `tests/test_video_preview.py`
(3), and one more in the same group.

**Owner action:** install FFmpeg and put both binaries on the PATH, then
restart JARVIS. Nothing else is needed — the tree already asks for it by
name.

## 3. Tesseract OCR — a feature dependency

`core/ocr.py::tesseract_executable()` looks for `tesseract` on the PATH
and then in `C:\Program Files\Tesseract-OCR`. Without it, **a scanned
PDF with no text layer cannot be read at all** — the reader says so
plainly rather than guessing. Four checks skipped:
`tests/test_ocr.py`.

**Owner action:** install Tesseract OCR (with the English language
data). The tree already looks in the standard Windows folder, so no PATH
change is needed if it is installed there.

## 4. OpenSSL — not needed, and the gate was wrong

The bridge creates its own self-signed certificate, and
`remote/certificate.py::find_openssl()` looks on the PATH **and** in the
places Windows keeps it — including
`C:\Program Files\Git\usr\bin\openssl.exe`, which is on this machine
because Git for Windows ships one.

The product could therefore always make a certificate here, but the
**tests** asked a narrower question — `shutil.which('openssl')`, the PATH
alone — so six checks skipped and the bridge's certificate path was left
unverified on this machine.

**Fixed in this branch:** the tests now ask the same question the product
asks. The six checks run and pass here: the certificate is created, the
fingerprint is stable, a half-present pair is refused, and the pairing
code carries the fingerprint.

**Owner action: none.**

## 5. Symbolic links — a Windows privilege, not a package

Windows only lets an unprivileged process create a symbolic link when
**Developer Mode** is on or the process is elevated. Nine checks skipped
with `WinError 1314`: the linked-destination guards in
`tests/test_browser_artifact_download.py`, `tests/test_capcut_voice_commands.py`,
`tests/test_provider_artifact.py`, `tests/test_core.py`,
`tests/test_coding_workspace.py` and `tests/test_mission_tools.py`.

These checks ask *"can a link point somewhere else, and is that
refused?"* The **refusal is already in the code** and is exercised
without a link; only the "and if there is one" half is skipped.

**Owner action (optional):** turn on Developer Mode
(*Settings → Privacy & security → For developers*), or run the suite
from an elevated prompt. Nothing in the product needs it.

## 6. The development dependencies — the one that blocks the source rows

`setup.cmd` installs `requirements.txt`, `pythonnet` and `pywin32`. It
does **not** install `requirements-dev.txt`, which is where `pytest`
lives. So on a checkout built by `setup.cmd`:

```
VERIFY_JARVIS.cmd  ->  SKIP: pytest is unavailable. Install requirements-dev.txt to run the tests.
```

The acceptance runner works around this by finding another Python that
already has pytest and putting the checkout's own `.venv` packages on
the path — and it says which interpreter it used. But the clean answer is
one command:

**Owner action:** `pip install -r requirements-dev.txt` inside the
checkout's `.venv`, once. This is the only line in this document that
installs anything.

## 7. Azure Speech and Docker — opt-in, and not dependencies

* **Azure Speech (3 skips):** `tests/test_azure_tts.py` needs a real
  Windows output device *and* an explicit live opt-in with the owner's own
  key. It is deliberately off until the owner turns it on.
* **Docker (3 skips):** `tests/test_container_integration.py` needs
  "explicitly enabled local Docker acceptance testing". The container
  runner is there; the acceptance is the owner's to enable.

**Owner action: none, unless the owner wants those features.**

---

## 8. What is *not* a dependency gap

These were checked and are not missing anything:

| Thing | How it was checked |
| --- | --- |
| The browser | The real Chrome on this machine starts and fetches a file; the download probe passes |
| The provider profiles | The browser agent's own profiles are created on demand; the owner signs in by hand |
| The local speech models | The recogniser path is present; the models themselves are the owner's choice |
| PySide6, pythonnet, psutil, pypdf, httpx, keyring, qrcode, numpy, pywebrtc-audio, playwright | All present and verified by `VERIFY_JARVIS.cmd` (13 of 13 checks pass) |

---

## 9. The one line to copy

```
pip install -r requirements-dev.txt
```

inside the checkout's `.venv`, for the source suite to run from the
checkout's own environment. Everything else above is optional, and
nothing above has been installed.

---

Author: M. Mihran
