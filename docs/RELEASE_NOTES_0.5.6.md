# Pixelscroll 0.5.6 – Narration runtime reliability

**Fix:** When Windows uv's `audio-env/Scripts/python.exe` trampoline exists but cannot launch its underlying managed Python (e.g. `entity not found (os error 2)`), Pixelscroll no longer reports the narrator as Installed. It runs a lightweight Python launch/prefix probe; status shows **Repair required** and provides the original failure details. Production jobs fail early with an actionable repair message instead of a cryptic uv error.

**Repair:** The Local tools repair workflow now creates the new narration environment **at the final location**, using the concrete uv-managed CPython 3.11 executable rather than the minor-version alias. The previous environment is moved aside and is restored on setup failure. The installer tests the real Kokoro narration and verifies that the launcher works before marking the replacement ready. Existing Projects and model-cache directories are not removed.

**Workaround for existing audio:** In Audio & video, uncheck **Redo everything from scratch**, then choose **Video only** to export using previously generated narration, provided all required audio is already present.

**Diagnostics:** `scripts/diagnose_narration.ps1` is read-only and prints the audio-env launcher status, `pyvenv.cfg`, managed Python entries, and actual launcher startup output. It does not edit files.

**Limitations:** The uv trampoline may also fail due to Windows token restrictions, cloud-filesystem mount points, or a missing managed base interpreter. This build detects the fault and repairs the environment path safely, but cannot guarantee recovery from an OS-level traversal restriction. Windows installer compilation and the complete frontend npm production build have not been verified in this Linux environment. Camera smoothness requires separate visual acceptance testing.
