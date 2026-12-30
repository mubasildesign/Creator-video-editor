# Creator Video Editor

Turn a narrated recording into a landscape film, a set of social reels, or both. Start with one video of the speaker. If you also have a screen recording, animation or illustrated explainer, supply it as a second video. The edit keeps the presenter’s voice running across visual changes.

## Start in Codex

1. Unzip the download. For project-level discovery, place the entire `creator-video-editor` folder under `.agents/skills/` in your project. You can also point Codex directly at the extracted [SKILL.md](SKILL.md).
2. Attach the footage or give Codex an accessible local path. Include any existing transcript, logo, required wording or timestamped notes you want it to use.
3. Start with **“Use $creator-video-editor on this recording. Ask me for the editing brief before you start.”**

For an open brief, the editor asks about the audience, takeaway, outputs, target length, style, and must-keep or must-cut moments. You can reply in your own words or delegate choices. For example:

> This is for first-time managers on LinkedIn. Make one landscape film and two portrait reels under 45 seconds each. Keep the example about giving feedback. Animate the three steps as I say them. Use English captions and leave the music off.

The editor recaps your choices before editing. With a complete brief, it can begin immediately.

## What you get

| Choose | Output |
| --- | --- |
| Full film | A 1080p landscape MP4, SRT captions, a local HTML review page and an export report. |
| Creator reels | Numbered MP4s with burned-in captions. Portrait is the default. Landscape and dual-format exports are available. |
| Sahaa reels | Illustrated opening, piano bed, caption styling and a logo reveal. The preset defaults to both orientations, with per-orientation ZIPs and music credits. |
| Film and reels | A film job and separate reel timelines built from the same source review. Each reel gets its own framing, caption timing and ending. |

## Add animation to a single video

Tell the editor what needs explaining or say “add animation where it helps.” It can generate a short label that slides in and fades, or reveal numbered steps as the speaker introduces them. The editor chooses the words and timing from the brief and recording. The bundled renderer draws the motion locally. Custom illustrated sequences can be added as a separate B-roll asset.

For manual editing, add the following field to the film’s `plan.json` or to one object in the reel manifest’s `reels` array. Times are seconds on the **finished output**. Film times include any opener and pause cuts. Reel times start at the first frame of that reel. Omit `step` and `total` for a plain label.

```json
"animations": [
  {"start": 2.0, "end": 4.5, "label": "Describe the behavior", "step": 1, "total": 2},
  {"start": 5.2, "end": 8.0, "label": "Explain the impact", "step": 2, "total": 2}
]
```

Use short labels that fit the portrait crop. Give each cue its own interval, check it against the spoken phrase, and preview it with captions visible.

## Run the tools directly

Use Python 3.10+, FFmpeg and FFprobe on your path. The FFmpeg build needs libx264, AAC, libass and ebur128. Run these commands from the extracted skill folder:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

**Single-video film.** Analyze the recording, inspect the proposed plan, then render. Use an installed local Whisper model or pass a reviewed word-level JSON transcript with `--words` in place of `--model`. For a paired edit, add the second video immediately after the presenter filename.

```sh
python scripts/editor.py analyze presenter.mp4 --model /path/to/local-model --out job/film
# Edit job/film/plan.json to set the mix, choose visuals and time animation cues.
python scripts/editor.py render --out job/film
python scripts/editor.py verify job/film/film.mp4
```

**Single-video reel.** Save this as `reel.json` beside a narrated `presenter.mp4` of at least six seconds. Replace the sample timings and wording with the actual recording. The `voice.start` and `a_start` values refer to the original file.

```json
{
  "preset": "creator",
  "sources": {"a": "presenter.mp4"},
  "reels": [{
    "id": "01-feedback",
    "scenes": [{"view": "a", "a_start": 0, "duration": 6, "voice": {"start": 0}}],
    "captions": [{"start": 0.2, "end": 2.3, "text": "Start with what you observed."}],
    "animations": [{"start": 0.4, "end": 2.8, "label": "Observation"}]
  }]
}
```

```sh
python scripts/render.py reel.json --out job/reels --aspect 9x16
```

For a correction, use the approved manifest, give the renderer a new output folder, and pass `--reel 01-feedback` to render only that reel. For the full plan fields, supported shot layouts, and audio repairs, see the [film CLI guide](references/run.md), [reel timeline guide](references/timeline.md), and [Sahaa example manifest](references/example-plan.json).
