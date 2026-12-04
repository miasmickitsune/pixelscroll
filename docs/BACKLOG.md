# Pixelscroll — production-driven development backlog

Baseline: 0.6.5 (user-reported 29/29 Windows acceptance checks); current source candidate: 0.7.0 Alpha 1. Updated 2026-12-04. See release notes for implementation and validation status. First complete production finished; priorities below are proposed, not committed release scope. Keep image generation manual in a separate ChatGPT chat; no chat-site automation or required API keys.

## Issues and feature candidates

| ID | Item | Proposed priority / status |
|---|---|---|
| PS-001 | Direct script/beat JSON import from file; retain paste and support drag/drop; validate before applying | Implemented in 0.6.5; Windows UI QA passed (user report) |
| PS-002 | Installed app Copy prompt reports template missing; reproduce and fix packaging/path issue | Frozen resource lookup fixed in 0.6.5; installed QA passed (user report) |
| PS-003 | Import/export reusable art styles as JSON: `name`, `description` | Implemented in 0.6.5; Windows UI QA passed (user report) |
| PS-004 | Batch style import, duplicate-name handling | Implemented in 0.6.5; Windows UI QA passed (user report) |
| PS-005 | Separate character sheet layout instructions from scene page layout | Medium |
| PS-006 | Render a selected range of beats/pages as preview | High |
| PS-007 | Beat-synchronized panel scrolling, with smooth transitions and continuous mode retained | High, design/test first |
| PS-008 | Global narrator speed, voice audition and convenient narration preview | Implemented in Alpha 1; Windows QA pending |
| PS-009 | Explicit pauses and improved narration pacing | High |
| PS-010 | Separate speaker identity from visual character assignments | Medium |
| PS-011 | Multiple speakers within one visual beat | Medium |
| PS-012 | Alternative expressive TTS engine support | Research only |
| PS-013 | Optional background music/environmental ambience | Medium |
| PS-014 | Per-beat narration overrides and pronunciation controls | Medium |
| PS-015 | Audio mastering and loudness normalization; compare actual output, avoid clipping | High |
| PS-016 | Auto-advance bulk upload starting point to next missing image after successful upload | Implemented in 0.6.5; Windows UI QA passed (user report) |
| PS-017 | Procedural batch wrapper: separate tool tasks, one page per isolated prompt, no merged pages, inspect and track output | Optional experiment in 0.6.5; A/B evaluation pending |
| PS-018 | Stable absolute page/slot numbers in all exported prompts, optional manifest and filename suggestions | Absolute slot labels in copied scene prompts; manifest deferred |
| PS-019 | Continue-safe batch workflow: resume first unfinished page, avoid regenerating approved pages | Prompt instructions added; external behavior unverified |
| PS-020 | Optional continuity reference suggestions: canonical character sheets plus relevant approved previous scene/location | Optional previous approved image instruction; automatic reference selection deferred |
| PS-021 | Default batch size five; three for difficult scenes, allow user choice; no unverified universal limit claim | Default five in 0.6.5; external behavior unverified |
| PS-022 | Skip already-filled slots by default in missing-only bulk upload; explicit replace mode; show mapping before committing | Implemented in 0.6.5 UI with backend missing-only protection; QA passed (user report) |
| PS-023 | Investigate numbered generated file export and one ZIP download; fallback to manual download/import; never promise unsupported file access | Optional conditional ZIP request only; external capability unverified |
| PS-024 | Hide FFmpeg console windows during desktop production; preserve diagnostic output | Render and diagnostics subprocess flags added; Windows QA passed (user report) |
| PS-025 | Report progress during clip joining and final encoding, not only per-image rendering | Stage messages implemented; live encoding percentage deferred |
| PS-026 | Profile and optimize long-video assembly speed and memory usage | High, benchmark first |
| PS-027 | Location and environment reference library | High |
| PS-028 | Recurring object and equipment reference library | High |
| PS-029 | Scene continuity and character-state tracking | Medium |
| PS-030 | Export numbered illustration review sheets with narration and visual descriptions | High |
| PS-031 | Detect potentially duplicated or incorrectly sized uploaded illustrations | High |
| PS-032 | Export timestamped video review data and SRT subtitles | High |

| PS-033 | Retry portable ZIP compression on transient Windows file locks | Implemented in 0.6.5 packaging follow-up; packaging/install completed (user report) |
| PS-034 | Package an existing verified-version build without recompilation | Explicit `-ReuseBuild` option implemented; source freshness not checked |
| PS-035 | Review dependency vulnerabilities and reproducible builds | Pending audit; no forced upgrades |

## Outstanding user test — keep visible until completed

**Sequential image generation: minimum 10 actual generated pages**, at least two batches of five. Prompt construction passed Windows QA but image generation has not been tested due to quota. Record distinct outputs, missing/duplicate pages, collages, continuity, ordering, manual interventions and whether resume works. Fewer than ten pages does not count as completing the test. No user data or story assets in the public repository.

## Acceptance criteria for image workflow

- Number each image slot with a stable project identifier and absolute page number; never put numbering inside the artwork unless requested.
- One generated image per page, three internal panels for the current production; no combining separate pages into a contact sheet.
- Generate in order, inspect output if accessible, mark complete only once a distinct correct image exists; stop when blocked rather than claiming completion.
- Keep canonical references authoritative; last approved page is optional continuity reference, not a replacement for character sheets. Avoid reference chaining across unrelated scenes.
- Prompt-driven verification, filename control, ZIP access and multiple sequential calls in consumer ChatGPT are unverified capabilities; a prompt cannot grant tools. No website automation.
- Import mapping should survive random download names, missing files, duplicate files and out-of-order arrivals. Advance only on confirmed success; never silently overwrite existing artwork. Keep intentional replacement/version history.
- A/B test existing and procedural prompts with equivalent batches of 3 and 5, repeat with distinct scenes. Log first-pass correct pages, duplicates, merged pages, manual interventions, elapsed active work and total time. Test ZIP export separately. Adopt only improvements with observed benefits.


## Scope

First full production validated the manual image workflow and identified narration, scrolling, upload and final assembly friction. Preserve project compatibility. See version-specific release notes for current implementation status. Priorities remain provisional.
