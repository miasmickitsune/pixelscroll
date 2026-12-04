# Producing a novel with Pixelscroll

Treat the novel as a **series**. Use a separate Pixelscroll project per episode, usually 20–40 minutes of finished video as a starting point, with breaks chosen for narrative quality. Longer 60–120 minute parts can work for audiobook-style uploads if audience retention justifies them. Avoid building a several-hour video as one project.

## Organization

- Make a series outline listing acts, chapters, continuity details, and episode boundaries.
- Store one project's narration beats and image units per episode. Name projects consistently (`Novel — E01 — ...`, `E02`, ...).
- Reuse a named art style, character reference sheets, casting/voice IDs, and a continuity document between episodes. The art-style library is shared across projects, but characters and their sheets must currently be recreated/uploaded for each project.
- Finish and independently verify each episode's MP4 before starting the next. Keep project backups.
- If desired, concatenate *verified rendered episodes* later with a separate FFmpeg/desktop editing tool; ideally use consistent frame rate, resolution, and codecs, with a final sync check. A full compilation should be an additional deliverable, not the only master copy.

## Synchronization

Long duration does **not** inevitably create audio/image drift. Pixelscroll assembles narration in beats rather than recording a single very long audio stream. Drift usually comes from duration rounding, incorrect trims, mismatched frame rates, reused stale caches, and repeated re-encodes. Make sync manageable by testing representative beats, maintaining a fixed FPS, and validating the completed episode's opening, midpoint, and ending in an external player.

## Quality threshold

Before committing to a full novel, produce one publishable pilot episode. Plan hooks, episode length, strong visual variation, purposeful illustrations, sound design, and proper title/thumbnail work. Static image camera movement alone may be insufficient for every scene; use an external editor when necessary. If adapting an existing novel, confirm that you have the rights or permission needed to publish the adaptation.
