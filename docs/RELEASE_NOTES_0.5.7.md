# Pixelscroll 0.5.7 — Smooth camera renderer

The existing `zoompan` camera movement quantized crop offsets to whole pixels,
which produced still frames alternating with visible jumps on intricate images.
The new video renderer uses per-frame, cubic-interpolated perspective sampling
with symmetric fractional source coordinates. This is a centered Ken Burns
push, not image/object animation. The motion runs through the crossfade tail.
No new Python or frontend dependencies.

Cached video clips invalidate automatically via `CACHE_VERSION`; you do not
need to force narration regeneration or delete earlier projects. To update an
existing project, select **Video only** (keep **Redo everything from scratch**
unchecked) and let it generate a new export, then use Reload latest preview.

Validation: dedicated regression checks and a direct FFmpeg motion render.
Windows packaging must still be compiled and tested on Windows.
