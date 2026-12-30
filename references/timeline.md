# Timeline and renderer

Run from any directory with Python 3.9 or newer and `ffmpeg` and `ffprobe` on PATH. The FFmpeg build needs H.264 encoding with libx264, AAC, libass, and the ebur128 filter. Install the requirements in your chosen Python environment if needed. Use an available Arial or compatible Sans font for captions and Georgia Bold or DejaVu Serif Bold for title cards. Set `hook_font` in the plan to override the title font.

```sh
python3 -m pip install -r /path/to/creator-video-editor/requirements.txt
python3 /path/to/creator-video-editor/scripts/render.py project/edit-plan.json --out project/exports
```

Original Sahaa plans with an opening illustrated hook on every reel also work without a preset field. The example uses `"preset": "sahaa"`. This preset adds the illustrated hook, piano, automated cues and logo described below. For ordinary creator reels, use `"preset": "creator"` (default). Open with an A, B, split or card scene. Supply B only for scenes that use it. The creator mix uses narration and any explicit cues. Creator exports default to portrait, Sahaa to both sizes. Pass `--aspect 16x9` or `--aspect 9x16` to choose. Repeat the flag for both.

## Source review and transcription

Probe duration, rotation and audio streams first. Extract a representative mono WAV if needed. For local word-level transcription, `scripts/transcribe.py` uses Faster Whisper with a locally available model folder or cached model ID. Install `faster-whisper` separately when using this adapter. Local Whisper CLI or an existing transcript with word times also works. On Apple Silicon, an available MLX Whisper installation can accelerate long footage. Confirm ASR numbers, names and technical terms against the speaker and cut brief. Use source filenames and actual timestamps in the manifest.

```sh
python3 /path/to/creator-video-editor/scripts/transcribe.py presenter.mp4   --model /path/to/local-whisper-model --language en --out presenter.words.json
```

For visual review, use `ffmpeg -ss 60 -i animation.mp4 -vf "fps=1/2,scale=240:-2,tile=5x4" -frames:v 1 section.jpg` and adjust the start time. A sheet with sampled frames helps select candidates. Seek around each candidate at frame accuracy before setting cues. Use the actual motion timestamp. A caption's timestamp may be earlier or later than the visual.

## Plan fields

See [the example manifest](example-plan.json). Paths are relative to the manifest by default. Use `sources.a` for the speaker and supply `sources.b` only when a scene shows B-roll. Both presets support a single narrated recording. Add optional [generated motion cues](../README.md#add-animation-to-a-single-video) to an individual reel. Additional keys may point to rerecorded audio files. Start times are source seconds. The renderer rounds scene lengths to the nearest frame at 30 fps. Set caption and cue times relative to the new reel, beginning at the hook. Keep durations precisely on frame boundaries when constructing many scenes.

| Field | Use |
|---|---|
| `reels[].id` | Unique lowercase slug with a numeric prefix, used in filenames. |
| `scenes[].view` | `hook` first, then `a`, `b`, `split`, or an optional `card`. The logo is appended automatically. |
| `duration` | Scene length in seconds. Supply video handles sufficient for every requested source range. |
| `voice` | Object with `source` (defaults to `a`), `start` and optional `gain_db`. Required for hook, A-roll, B-roll and split. A card can omit it for an instrumental hold. Continuous segments from the same take share one unbroken audio slice. |
| `lines`, `motifs` | One to three hook lines and exactly two topical motifs. Available motifs include `ear`, `book`, `tv`, `wave`, `letters` and `bubble`. On a card, `lines` contains the full approved text. |
| `a_start`, `b_start` | Visual source offsets, required by their view. For splits, use both. `a_fit` and `b_fit` can be `contain` or `cover`. Defaults fill A-roll and preserve full B-roll. Use `a_focus` or `a_focus_9x16` from 0 to 1 to keep the presenter on screen. |
| `captions` | Non-overlapping `start`, `end`, and `text` entries. Optional `emphasis` exact substrings add warm accents. Use a JSON newline between the two display lines. `y_fraction` optionally moves a bubble clear of the artwork. Keep the two layouts safe. |
| `cues` | `at` in reel seconds and `kind` from `air`, `paper`, `tap`, `bubble`, `rise`, `fall`. Optional `gain_db` and `pan` fine-tune a cue. The intro and logo cues are automated. |
| `music_db`, `music_start` | Optional offset from the V2 music level and start location within the bundled CC0 recording. Start at zero for consistent branding. The track wraps for edits longer than the available recording. Use a musically matched edit when the wrap is audible. |

The bundled renderer cuts by default, unifies continuous voice across visual changes, and supports basic caption fades and designed rail styling. For editorial dissolves, intricate compositing, animated caption layouts, detailed audio restoration or partial pickups needing time stretch, prepare the necessary assets with FFmpeg or author the more elaborate originals in HyperFrames or Remotion. Keep the same timing, mix and QA criteria.

The renderer validates both encodes, measures the encoded true peak of the shared mix, and writes orientation ZIPs with credits. Use `--reel 02-title` for a revision. Point `--out` at a new folder for versions or partial batches. Keep your source manifest with the current source files so relative paths continue to resolve. The copy of the manifest in the output records the decisions; its relative paths still refer to the original project.
