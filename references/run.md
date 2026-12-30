# Running the skill

## Codex and the command line

Run the commands from the combined skill folder.

Use Python 3.10+, FFmpeg with libx264 and libass, FFprobe, and DejaVu Sans Bold (Arial Bold also supported on macOS). Install the pinned dependency ranges into a virtual environment. Use the same environment for all three commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/editor.py analyze "/input/presenter.mp4" "/input/animation.mp4" --out ./job --language en
# Inspect and revise job/plan.json
python scripts/editor.py render --out ./job
python scripts/editor.py verify ./job/film.mp4
```

`run` combines analysis and draft rendering with the same options. The default ASR downloads the named `small` model on first use. For an offline job, pass an existing local faster-whisper model directory with `--model`, or supply a word-level JSON array with `--words`. These are source A-roll times in seconds.

```json
[
  {"word": "Welcome", "start": 0.24, "end": 0.68},
  {"word": "back.", "start": 0.69, "end": 1.09}
]
```

Use SDR BT.709 inputs with synchronized audio and video start timestamps. Conform HDR material with tone mapping and retain any needed audio lead-in when normalizing stream starts. The renderer checks these conditions before editing.

Word timing is required. Supply a reviewed transcript when accuracy matters or the model misses names and numbers. The CLI keeps `words.json` in source time. After an audio repair, the render re-transcribes the edited clean narration. Supply `--edited-words` for an approved transcript already on final-film time.

For a single narrated recording, omit the animation filename in either command. A single-source film plan starts with an empty shot list. Add output-timed motion cues using the [single-video example](../README.md#add-animation-to-a-single-video). Paired plans keep their existing B-roll fields and defaults.

## Cloud or container

The Dockerfile installs FFmpeg, fonts and the CPU transcriber. Keep the inputs and job directories mounted. Paths in the plan must resolve inside the container at render time.

```sh
docker build -t creator-video-editor .
mkdir -p job model-cache
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/input:/input:ro" -v "$PWD/job:/job" -v "$PWD/model-cache:/cache" \
  creator-video-editor analyze "/input/A-roll.mp4" "/input/B-roll.mp4" --out /job --language en
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/input:/input:ro" -v "$PWD/job:/job" -v "$PWD/model-cache:/cache" \
  creator-video-editor render --out /job --jobs 2
```

Use the same entrypoint on an ordinary Linux worker without Docker. The worker needs storage for intermediate picture and PCM audio, plus writable space for the model cache. The source media is read from local files. Separate cloud publishing or sending is a separate user action. Download the job's review artifacts together because the HTML uses relative files.

## Edit the plan

All times here are seconds **on A-roll before editing**. Inspect the automatically estimated offset. `B time = A time + offset_seconds`. A verified offset can be supplied with `--b-offset`. For drift or separately assembled animation, conform B-roll first or use an optional NLE or HyperFrames manual timeline that honors mapped source time. Avoid applying a global offset to mismatched pacing.

| Field | Meaning |
| --- | --- |
| `shots` | Array such as `{"start":36.2,"end":42.5,"layout":"split"}`. Gaps use A-roll. `B` is full animation. The compiler centers dissolves on each listed start and end. Keep space between adjacent shots, and place raw camera jump frames fully inside B. |
| `dissolve_seconds` | Default .34. Use 0 for a deliberate straight cut. |
| `pauses` | Array of `[start,end]` source ranges entirely inside B-roll. Captions must have no spoken tokens in those ranges and the audio needs a quiet tail. The renderer dissolves across the shortened animation and applies tiny audio fades. Remove a suggested pause if it includes a purposeful breath or speech. |
| `narration_gain` | Optional array such as `{"start":0,"end":48,"db":5.5}` for a measured quiet section, with short gain ramps. |
| `repairs` | Array such as `{"start":120.4,"end":122.9,"path":"/input/retake.wav","take_start":2.3,"take_end":4.7}`. The engine matches broad tonal balance, adjusts tempo and crossfades the joins. |
| `logo` | Absolute path to a supplied PNG, preferably transparent. Convert vector artwork to transparent PNG if needed. `intro_seconds` and `outro_seconds` select durations. Either can be zero. |
| `subscribe` | Enables a small subscribe-and-bell graphic in an eligible presenter-only shot near the midpoint. Omit the cue when the user wants a quiet or branded treatment without a CTA. |
| `cues` | Optional array `{"time":208.2,"kind":"tap"}`. Use `soft`, `tap`, or `bell`. An empty array enables restrained automatic cues at a logo introduction and separated split-screen entries. |
| `music` | Enables an original synthesized instrumental bed with speech-driven ducking. |
| `sound_effects` | Optional boolean, defaults to true. |
| `music_gain_db`, `effects_gain_db` | Independent adjustments. Numbers above zero raise the relevant stem. The report shows peak level and the typical speech margin. |

The reviewer page, report, MP4 and SRT are `review.html`, `report.json`, `film.mp4` and `captions.srt`. Working files stay in the job folder. Use a separate job directory for parallel outputs or to preserve review history. A failed render leaves the last verified film intact.

## Audio-only revision of an existing master

Use a separate JSON file containing the same repair array, with start and end times now on the approved master.

```sh
python scripts/editor.py repair approved.mp4 --patches patches.json --output corrected.mp4
```

The command stream-copies the picture, compares picture packet hashes and verifies the audio duration. For a mixed master, correct the clean-dialogue export if it exists, then remix its synchronized bed and effects so the music continues across the repair. Keep caption corrections within the user's requested scope.
