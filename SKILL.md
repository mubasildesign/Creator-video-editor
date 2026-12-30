---
name: creator-video-editor
description: Edit one narrated video or paired presenter and B-roll footage into a long-form talking-head video, standalone social reels, or both. Use for presenter and illustrative B-roll edits, generated motion callouts, captioned vertical cutdowns, Sahaa branded reels, and revisions to an existing edit.
---

# Creator Video Editor

## Get the brief before editing

Check the attachments and the choices the user has already supplied. For an open-ended request, ask one short round of questions in plain language and wait for the answer before cutting or rendering. Use selectable choices when available, allow free text, and offer “choose for me.” Ask only what remains relevant:

1. Which recording should I edit, who is it for, and what should viewers take away? Request the file or an accessible path if it is missing.
2. What should I deliver: a full video, reels, or both? For which platform, target length, and reel count?
3. How should it look and sound? Offer presenter-led, light animated explanations where useful, or a supplied brand style. Ask about caption language, music and a logo only where those choices affect the cut.
4. Which moments, wording or disclaimers must stay, and what should I cut? Invite timestamps, a transcript or brand assets if they have them.

Summarize the chosen deliverables and constraints in one or two sentences, then start. A complete brief or “choose for me” can go straight to that recap. Ask a follow-up only when a remaining conflict or missing input blocks the edit. The CLIs consume the resulting plans; conduct this intake in the conversation.

## Review the source once

Probe each input for duration, rotation, frame rate and audio streams. Identify the speaker by listening. Use their clean narration as the timing reference. Use supplied word timestamps or transcribe locally. Review names, numbers and qualifiers against the recording. When supplied, sample B-roll across the session and seek around promising moments to log exactly when each graphic becomes readable. Record source file, in/out times and what each visual explains. Keep the source media local unless the user authorizes external processing.

## Choose the edit

- **Full video.** Follow [long-form editing](references/editing.md) and [CLI and plan fields](references/run.md). Analyze the presenter and any supplied illustration file into a fresh job folder. For paired footage, check sync across the beginning, middle and end. Revise the plan before rendering. Cover camera jumps with a relevant graphic, hold through its explanation, and return to the speaker for the takeaway. Deliver the reviewed film and matching SRT. Keep the review page and report together with the edit.
- **Creator reels.** Choose the requested number of moments with a clear opening, enough context to stand alone and a payoff. Retain qualifiers that change the meaning of a cut. Use the [reel timeline and renderer](references/timeline.md) with the creator preset. Start on the strongest spoken line, reframe the speaker for the chosen aspect and place captions clear of faces, labels and platform controls. Use separate source positions for narration and picture so B-roll can cover trims without restarting the voice.
- **Sahaa reels.** For the Sahaa brand, select the Sahaa preset and follow its [edit and sound guide](references/edit-and-sound.md). Adapt the [example plan](references/example-plan.json) to the actual footage. When no count is specified, aim for eight only if there are eight distinct, complete ideas. Compare the exports with the [portrait](references/final-v2-9x16.mp4) and [landscape](references/final-v2-16x9.mp4) examples.
- **Full video plus reels.** Share the source transcript, sync checks and B-roll log. Keep a film job and a separate reel manifest. Plan each reel from the source ranges, including any approved retakes that affect it. A film pause trim, opener or repair can shift the film clock. Map back to source before selecting reel ranges, then time captions and effects from zero on each reel. Render from the sources to preserve portrait framing and prevent double captions.

## Work from one recording

Keep the presenter as the picture and narration source. For a film, omit the second positional input. For reels, provide only `sources.a` and choose A, card, or Sahaa hook scenes. If the speaker explains a sequence, reveal a numbered step on the matching phrase. If they introduce a term, briefly show its name. For a personal story, hold on the speaker when their expression carries the moment. Use only labels and numbers supported by the recording or brief.

Author an optional `animations` array in the film plan or individual reel. The renderer generates and composites each label locally. See the [motion cue example](README.md#add-animation-to-a-single-video). Keep cues short enough to read in the chosen aspect, check faces and captions for collisions, and revise after viewing the export. For detailed illustration work beyond labels, steps and the supplied Sahaa hook artwork, use the project's motion tooling and deliver the resulting animation as B-roll.

## Review and revise

Inspect each exported format. Check the opening, a camera splice, the longest caption, a graphic with small labels, and the ending. Listen across narration joins and effects, and verify the encoded audio and video lengths. For Sahaa, audition the piano under speech and the logo tail. Record which playback checks were possible. Deliver the requested formats and retain the plans for revisions.

For a correction, start from the approved plan in a new output directory. Render just the affected reel IDs with `--reel`. For a dialogue-only long-form repair, use the stream-copy repair command in the CLI guide and check the repaired sentence against its captions. Use the [long-form integrations](references/integrations.md) or [reel integrations](references/skill-crosswalk.md) for custom motion when the project calls for it.
