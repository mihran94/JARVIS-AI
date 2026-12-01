# Mark LVII — licensing review before the bridge is ported

Author: M. Mihran (owner) · Reviewed for pull request #91, before any
of it is integrated.

## What the material is

PR #91 adds a **bridge and a plugin**, not the Mark LVII application:

| File | What it is | Whose code is it |
| --- | --- | --- |
| `scripts/mark_bridge.py` | a local bridge that runs existing JARVIS actions for the plugin, over a local port | **JARVIS's own** code |
| `integrations/mark/jarvis_spoken.py` | the spoken router that the plugin loads | **JARVIS's own** code |
| `integrations/mark/jarvis_pc_projects.py` | a native Mark plugin: opened and saved projects | **JARVIS's own** code |
| `integrations/mark/install_spoken.py` | the installer that patches the speech hook into a Mark checkout, with backups | **JARVIS's own** code |
| `integrations/mark/Install-MarkPlugin.ps1` | the Windows installer for the plugin | **JARVIS's own** code |
| `integrations/mark/README.md` | the instructions for the owner | **JARVIS's own** code |
| `licenses/Mark-LVII.CC-BY-NC-4.0.txt` | the upstream licence, kept as attribution | **third party** |
| `desktop/mark_reactor.py` | the three-dimensional holographic reactor | **third party**, adapted from Mark LVII |

The Mark LVII application itself is **not** copied into this repository.
The integration targets an installation the owner already owns, and the
installer copies JARVIS's plugin into it. The plugin's `from core import
confirm` is resolved by **Mark's own** `core/confirm.py` at runtime inside
the Mark process, not by JARVIS.

## The licence

**Mark LVII by FatihMakes is under Creative Commons
Attribution-NonCommercial 4.0 International (CC BY-NC 4.0).**
The canonical text is in `licenses/Mark-LVII.CC-BY-NC-4.0.txt`, and it is
the same licence the merged tree already names in
`docs/MARK_LVII_ASSISTANT.md`.

What that means here:

1. **Attribution.** The upstream author, the licence and the canonical
   link must stay with any Mark LVII material. The licence file and the
   plugin README both name them, and `docs/MARK_LVII_ASSISTANT.md` already
   records the constraint.
2. **Non-commercial.** CC BY-NC forbids commercial use of the licensed
   material. The ported files are JARVIS's own code, and the integration
   *uses* a separately installed Mark LVII; **no Mark LVII source is
   redistributed by this port except the licence text itself**, and the one
   adapted third-party file (`desktop/mark_reactor.py`) is **not ported at
   all** — see below.
3. **No proprietary bundling.** The merged tree's own guidance already
   says not to copy Mark's licensed graphics, assets or source into
   proprietary JARVIS binaries without permission. This port does not do
   that, and adds no new binary of any kind.

## What was left out, and why

**`desktop/mark_reactor.py` is not ported.** It is 336 lines adapted from
Mark LVII (PyQt6 rewritten to PySide6) and it draws the old flat ring
stack. The merged tree replaced that visual with the Sci-Fi HUD v2
(`desktop/hud.py`, `desktop/mcore_design.py`, `desktop/mcore_hud_state.py`,
`desktop/mcore_binding.py`), and the owner asked for the HUD v2 to be
preserved and for superseded interfaces not to be restored. Porting it
would have put an obsolete visual back and would have been the only
redistribution of third-party source in this pull request. The owner may
ask for it separately, with the licence and the non-commercial constraint
stated on the file.

## The decision the owner has to make

The bridge is useful only where Mark LVII is installed, and Mark LVII is
CC BY-NC. **The owner has to confirm that the non-commercial constraint is
acceptable for this repository.** For a personal project it is, and the
licence file is carried in the tree so the constraint travels with the
code. If JARVIS ever becomes a commercial product, this integration has to
be removed or the permission has to be obtained from the upstream author.

## What the port does not prove

The port is **source-level**. The bridge and the plugin are covered by
their own tests, and those tests are ordinary source tests. No Mark
installation was touched, no plugin was installed, and no voice was heard.
Real acceptance needs the owner's Mark LVII installation and the owner's
voice, and it is on the Windows handoff sheet.

---

Author: M. Mihran
