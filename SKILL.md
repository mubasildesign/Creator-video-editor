---
name: creator-video-editor
description: Edit creator footage into a long-form talking-head video, standalone social reels, or both. Use for presenter and illustrative B-roll edits, captioned vertical cutdowns, Sahaa branded reels, and revisions to an existing edit.
---

# Creator Video Editor

Choose the output from the brief. A pair of videos usually represents camera and illustration sources. The number of input files does not determine the number of deliverables.

## Review the source once

Probe each input for duration, rotation, frame rate and audio streams. Identify the speaker by listening. Use their clean narration as the timing reference. Use supplied word timestamps or transcribe locally. Review names, numbers and qualifiers against the recording. Sample B-roll across the session and seek around promising moments to log exactly when each graphic becomes readable. Record source file, in/out times and what each visual explains. Keep the source media local unless the user authorizes external processing.

## Choose the edit

- **Full video.** Follow [long-form editing](references/editing.md) and [CLI and plan fields](references/run.md). Analyze the presenter and illustration files into a fresh job folder. Check sync across the beginning, middle and end. Revise the plan before rendering. Cover camera jumps with a relevant graphic, hold through its explanation, and return to the speaker for the takeaway. Deliver the reviewed film and matching SRT. Keep the review page and report together with the edit.
- **Creator reels.** Choose the requested number of moments with a clear opening, enough context to stand alone and a payoff. Retain qualifiers that change the meaning of a cut. Use the [reel timeline and renderer](references/timeline.md) with the creator preset. Start on the strongest spoken line, reframe the speaker for the chosen aspect and place captions clear of faces, labels and platform controls. Use separate source positions for narration and picture so B-roll can cover trims without restarting the voice.
- **Sahaa reels.** For the Sahaa brand, select the Sahaa preset and follow its [edit and sound guide](references/edit-and-sound.md). Adapt the [example plan](references/example-plan.json) to the actual footage. When no count is specified, aim for eight only if there are eight distinct, complete ideas. Compare the exports with the [portrait](references/final-v2-9x16.mp4) and [landscape](references/final-v2-16x9.mp4) examples.
- **Full video plus reels.** Share the source transcript, sync checks and B-roll log. Keep a film job and a separate reel manifest. Plan each reel from the source ranges, including any approved retakes that affect it. A film pause trim, opener or repair can shift the film clock. Map back to source before selecting reel ranges, then time captions and effects from zero on each reel. Render from the sources to preserve portrait framing and prevent double captions.

## Review and revise

Inspect each exported format. Check the opening, a camera splice, the longest caption, a graphic with small labels, and the ending. Listen across narration joins and effects, and verify the encoded audio and video lengths. For Sahaa, audition the piano under speech and the logo tail. Record which playback checks were possible. Deliver the requested formats and retain the plans for revisions.

For a correction, start from the approved plan in a new output directory. Render just the affected reel IDs with `--reel`. For a dialogue-only long-form repair, use the stream-copy repair command in the CLI guide and check the repaired sentence against its captions. Use the [long-form integrations](references/integrations.md) or [reel integrations](references/skill-crosswalk.md) for custom motion when the project calls for it.
