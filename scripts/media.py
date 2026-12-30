"""Media inspection and frame-bounded rendering."""
import json
import math
from pathlib import Path
import re
import subprocess

FPS = 30
RATE = 48000
SPF = RATE // FPS
CREAM = "0xfaf9f4"


def run(*args, cwd=None):
    result = subprocess.run(tuple(map(str, args)), cwd=cwd, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"{args[0]} failed")
    return result.stdout


def ff(*args, cwd=None):
    return run("ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args, cwd=cwd)


def probe(path):
    return json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path))


def stream(info, kind):
    return next((s for s in info["streams"] if s["codec_type"] == kind), None)


def validate_timing(info):
    v=stream(info,"video")
    if v and v.get("color_transfer") in ("smpte2084","arib-std-b67"):
        raise ValueError("Convert HDR footage to SDR BT.709 with tone mapping before editing.")
    a=stream(info,"audio")
    if a and v and abs(float(a.get("start_time",0))-float(v.get("start_time",0))) > 1/FPS:
        raise ValueError("Normalize the video and audio origins, preserving intentional lead-in silence, before editing.")


def video_frames(info):
    v = stream(info, "video")
    if not v:
        raise ValueError("Expected a video stream")
    return math.floor(float(v.get("duration", info["format"]["duration"])) * FPS + 1e-5)


def frame(t):
    return round(float(t) * FPS)


def decode(path, rate=RATE, channels=2):
    import numpy as np
    raw = ff("-i", path, "-map", "0:a:0", "-vn", "-ar", rate, "-ac", channels, "-f", "f32le", "-")
    return np.frombuffer(raw, dtype="<f4").reshape(-1, channels)


def scene_changes(path):
    proc = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-threads", "2",
                           "-i", str(path), "-an", "-filter_threads", "1",
                           "-vf", "scale=192:108,scdet=t=2.2", "-f", "null", "-"],
                          capture_output=True, text=True, check=True)
    return [float(v) for v in re.findall(r"lavfi\.scd\.time: ([\d.]+)", proc.stderr)]


def plate(graph, source, label, layout):
    common = "setsar=1,format=yuv420p"
    if layout == "A":
        graph.append(f"[{source['A']}]scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                     f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x151515,{common}[{label}]")
    elif layout == "B":
        graph.append(f"[{source['B']}]scale=1696:944:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                     f"pad=1920:1080:(ow-iw)/2:8+(944-ih)/2:color={CREAM},{common}[{label}]")
    else:
        # Fit both sources, including portrait and asymmetrically framed camera footage.
        graph.extend([
            f"[{source['A']}]scale=608:706:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad=608:706:(ow-iw)/2:(oh-ih)/2:color={CREAM}[l{label}]",
            f"[{source['B']}]scale=1176:706:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad=1176:706:(ow-iw)/2:(oh-ih)/2:color={CREAM}[r{label}]",
            f"color={CREAM}:s=1920x1080:r=30[bg{label}]",
            f"[bg{label}][l{label}]overlay=56:138:shortest=1[mid{label}]",
            f"[mid{label}][r{label}]overlay=688:138:shortest=1,{common}[{label}]",
        ])


def render_shot(path, sources, start, end, layouts, offset, bridge=None):
    args, graph = [], []
    base = ("A", "B")
    count = end - start
    for role in base:
        times = [start if bridge is None or j == 0 else bridge for j in range(len(layouts))]
        used = [(j, times[j]) for j, k in enumerate(layouts) if k in (role, "split")]
        if not used:
            continue
        distinct = dict.fromkeys(t for _, t in used)
        for at in distinct:
            number = args.count("-i")
            seek = at + (offset if role == "B" else 0)
            if seek < 0:
                raise ValueError("B-roll seek precedes its start")
            args += ["-threads", "2", "-ss", f"{seek/FPS:.9f}", "-i", sources[role]]
            labels = [f"[{role}{j}]" for j, t in used if t == at]
            filter_name = f"split={len(labels)}" if len(labels)>1 else "null"
            graph.append(f"[{number}:v]fps=30,settb=1/30,setpts=N,tpad=stop_mode=clone:stop_duration=0.1,"
                         f"{filter_name}{''.join(labels)}")
    for j, layout in enumerate(layouts):
        plate(graph, {k:f"{k}{j}" for k in base}, f"p{j}", layout)
    if len(layouts)==2:
        p = f"clip(T*30/{max(count-1,1)},0,1)"
        a = f"({p})*({p})*(3-2*({p}))"
        graph.append(f"[p0][p1]blend=all_expr='A*(1-({a}))+B*({a})'[v]")
    else:
        graph.append("[p0]null[v]")
    ff(*args, "-filter_complex_threads", 2, "-filter_complex", ";".join(graph), "-map", "[v]",
       "-an", "-r", FPS, "-fps_mode", "cfr", "-frames:v", count, "-c:v", "libx264",
       "-threads", 3, "-preset", "veryfast", "-crf", 16, "-pix_fmt", "yuv420p",
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", path)
    check_frame_count(path, count)


def check_frame_count(path, expected):
    v = stream(probe(path), "video")
    if not v or int(v.get("nb_frames", 0)) != expected or v["avg_frame_rate"] != "30/1":
        raise ValueError(f"Frame count or FPS mismatch in {path}: expected {expected} at 30 fps")


def assemble(files, out, durations=None):
    playlist = Path(out).with_suffix(".ffconcat")
    records = ["ffconcat version 1.0"]
    for i,path in enumerate(files):
        quoted = str(path.resolve()).replace("'", "'\\''")
        records.append(f"file '{quoted}'")
        if durations is not None:
            records.append(f"duration {durations[i]/FPS:.9f}")
    playlist.write_text("\n".join(records)+"\n")
    ff("-f", "concat", "-safe", 0, "-i", playlist, "-map", "0:v:0", "-c", "copy", out)
