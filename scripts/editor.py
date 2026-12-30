#!/usr/bin/env python3
"""Analyze, render and review a creator edit on a 30 fps timeline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import ImageFont
from scipy.io import wavfile

import captions
from motion import motion_events
from audio_mix import apply_repairs, exact_speech, make_mix, remove_pauses
from graphics import font_path, logo_clip, subscribe
from media import FPS, RATE, SPF, assemble, check_frame_count, ff, frame, probe, render_shot, stream, validate_timing, video_frames
from planning import build, compile_timeline, normalize_words, output_time, transcribe
from review import build as review


def dump(path,d):
    path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def analyze(args):
    work=args.out.resolve()
    work.mkdir(parents=True,exist_ok=True)
    if (work/"plan.json").exists() and not args.replace_plan:
        raise ValueError("A plan already exists. Use render or pass --replace-plan to regenerate it.")
    data=build(args.a_roll.resolve(),args.b_roll.resolve() if args.b_roll else None,work,args.words,args.model,
               args.language,args.b_offset,not args.skip_scene_scan)
    dump(work/"plan.json",data)
    print(f"Plan written to {work/'plan.json'}",flush=True)
    if args.b_roll and not data["sync"]["trusted"]:
        print("Sync was inconclusive. Review the two sources and enter a verified B-roll offset in plan.json.",flush=True)


def verify_pause_room(voice,pauses,limit_db):
    for a,b in pauses:
        sample=voice[a*SPF:b*SPF]
        smooth=np.sqrt(np.mean(sample.reshape(-1,SPF,2)**2,axis=(1,2)))
        if np.percentile(smooth,80)>10**(limit_db/20):
            raise ValueError(f"Audio remains active in the proposed {a/FPS:.2f}s pause. "
                             "Shorten or remove that trim in plan.json after listening.")


def subscribe_time(plan,jobs,pauses,intro):
    if not plan["subscribe"]:
        return None
    desired=plan["a_frames"]*.5
    clips=[(a,b) for a,b,k,p in jobs if k==("A",) and b-a>=frame(5.0)]
    if not clips:
        return None
    possibilities=[min(b-frame(4.5),max(a+frame(.5),round(desired))) for a,b in clips
                   if b>frame(10) and a<plan["a_frames"]-frame(6)]
    if not possibilities:
        return None
    at=min(possibilities,key=lambda v:abs(v-desired))
    return frame(output_time(at/FPS,pauses,intro/FPS))


def render(args):
    work=args.out.resolve()
    work.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".export-",dir=work) as stage:
        deliver=Path(stage)
        render_into(args,work,deliver)
        for name in ("captions.ass","captions.srt","output-words.json","report.json","review.html","film.mp4"):
            (deliver/name).replace(work/name)
    print(f"Review {work/'review.html'} · film {work/'film.mp4'}",flush=True)


def render_into(args,work,deliver):
    file=Path(args.plan).resolve() if args.plan else work/"plan.json"
    plan=json.loads(file.read_text(encoding="utf-8"))
    work.mkdir(parents=True,exist_ok=True)
    if plan.get("schema")!=1:
        raise ValueError("Unsupported plan version")
    paths={k:Path(plan[key]).resolve() for k,key in (("A","a_roll"),("B","b_roll")) if plan.get(key)}
    for key in paths:
        info=probe(paths[key])
        validate_timing(info)
        if int(plan[f"{key.lower()}_frames"])!=video_frames(info):
            raise ValueError(f"The {key}-roll duration changed after analysis.")
    words=normalize_words(json.loads((file.parent/"words.json").read_text(encoding="utf-8")),plan["a_frames"]/FPS)
    jobs,pauses,length=compile_timeline(plan,words)
    offset=frame(plan["sync"].get("offset_seconds",0))
    intro=frame(plan["intro_seconds"]) if plan["logo"] else 0
    outro=frame(plan["outro_seconds"]) if plan["logo"] else 0
    if min(intro,outro)<0 or max(intro,outro)>frame(10):
        raise ValueError("Keep each optional logo clip between zero and ten seconds.")
    view_frames=length+intro+outro
    voice=exact_speech(paths["A"],plan["a_frames"]*SPF)
    verify_pause_room(voice,pauses,plan.get("pause_max_rms_db",-31))
    for repair in plan["repairs"]:
        if any(repair["start"]<b/FPS and repair["end"]>a/FPS for a,b in pauses):
            raise ValueError("A narration repair overlaps a pause trim.")
    voice=apply_repairs(voice,plan["repairs"],work)
    for span in plan.get("narration_gain", []):
        a,b=map(frame,(span["start"],span["end"]))
        db=float(span["db"])
        if not 0<=a<b<=plan["a_frames"] or not -12<=db<=12:
            raise ValueError("Narration gain range or level is invalid.")
        gain=np.full((b-a)*SPF,10**(db/20),dtype=np.float32)
        fade=min(RATE//5,len(gain)//2)
        if fade:
            gain[:fade]=np.linspace(1,gain[fade],fade) if fade<len(gain) else 1
            gain[-fade:]=np.linspace(gain[-fade-1],1,fade)
        voice[a*SPF:b*SPF]*=gain[:,None]
    voice=remove_pauses(voice,pauses)
    if intro or outro:
        voice=np.pad(voice,((intro*SPF,outro*SPF),(0,0)))
    if len(voice)!=view_frames*SPF:
        raise ValueError("Picture and clean narration differ in length.")
    if plan["repairs"]:
        wavfile.write(work/"clean-narration.wav",RATE,voice)
        if args.edited_words:
            final_words=normalize_words(json.loads(args.edited_words.read_text()),view_frames/FPS)
        else:
            final_words=transcribe(work/"clean-narration.wav",args.model,args.language,work,view_frames/FPS)
    else:
        final_words=[{**w,"start":output_time(w["start"],pauses,intro/FPS),
                       "end":output_time(w["end"],pauses,intro/FPS)} for w in words]
    if not final_words:
        raise ValueError("Cannot create captions without timed narration.")
    dump(deliver/"output-words.json",final_words)
    font=str(args.font or font_path())
    face=ImageFont.truetype(font,46)
    captions.HEADER=captions.HEADER.replace("DejaVu Sans",face.getname()[0])
    (deliver/"fonts").mkdir()
    shutil.copyfile(font,deliver/"fonts"/"captions.ttf")
    captions.export(final_words,deliver,face,view_frames/FPS)

    with (deliver/"captions.ass").open("a",encoding="utf-8") as timeline:
        timeline.write(motion_events(plan.get("animations", []),1920,1080,view_frames/FPS,"Caption"))

    shot_dir=work/"picture-parts"
    shot_dir.mkdir(exist_ok=True)
    def render_one(indexed):
        i,(start,end,layouts,bridge)=indexed
        out=shot_dir/f"{i:04}.mp4"
        render_shot(out,paths,start,end,layouts,offset,bridge)
        return out
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pieces=list(pool.map(render_one,enumerate(jobs)))
    counts=[b-a for a,b,_,_ in jobs]
    if intro:
        pieces.insert(0,logo_clip(Path(plan["logo"]),intro,"intro",work))
        counts.insert(0,intro)
    if outro:
        pieces.append(logo_clip(Path(plan["logo"]),outro,"outro",work))
        counts.append(outro)
    assembled=work/"picture.mp4"
    assemble(pieces,assembled,counts)
    check_frame_count(assembled,view_frames)

    sub=subscribe_time(plan,jobs,pauses,intro)
    mixed,mix=make_mix(voice,plan,pauses,intro,sub)
    wavfile.write(work/"mix.wav",RATE,mixed.astype(np.float32))
    inputs=["-i",assembled,"-i",work/"mix.wav"]
    style="[0:v]settb=1/30,setpts=N,setsar=1,ass=captions.ass:fontsdir=fonts[captioned]"
    if sub is not None:
        overlay=subscribe(work,font)
        inputs+=["-framerate","30","-i",overlay/"%04d.png"]
        style+=f";[2:v]settb=1/30,setpts=N+{sub}[button];[captioned][button]overlay=76:842:eof_action=pass:repeatlast=0:enable='between(n,{sub},{sub+119})'[v]"
    else:
        style+=";[captioned]null[v]"
    staged=deliver/"film.mp4"
    ff(*inputs,"-filter_complex_threads",2,"-filter_complex",style,"-map","[v]","-map","1:a:0",
       "-r",FPS,"-fps_mode","cfr","-frames:v",view_frames,"-t",f"{view_frames/FPS:.9f}",
       "-c:v","libx264","-preset","veryfast","-threads",6,"-crf","17","-pix_fmt","yuv420p",
       "-c:a","aac","-b:a","256k","-movflags","+faststart",staged,cwd=deliver)
    check_frame_count(staged,view_frames)
    result=probe(staged)
    audio=stream(result,"audio")
    if not audio or abs(float(audio["duration"])-view_frames/FPS)>1/FPS:
        raise ValueError("Final audio duration differs from the picture.")
    ff("-xerror","-threads",4,"-i",staged,"-map","0:v:0","-map","0:a:0","-f","null","-")
    uncovered=[t for t in plan["detected_a_cuts"] if any(
                a<=frame(t)<b and any(k in ("A","split") for k in roles) for a,b,roles,_ in jobs)]
    flags=[]
    if uncovered:
        flags.append("Review visible A-roll cuts at "+", ".join(f"{t:.1f}s" for t in uncovered)+" (source time).")
    if plan.get("b_roll") and not plan["sync"]["trusted"]:
        flags.append("Audio match was inconclusive. The current render uses A-roll throughout.")
    if mix["typical_dialogue_over_added_db"] is not None and mix["typical_dialogue_over_added_db"]<12:
        flags.append("Listen for masking. The bed or effects run close to speech level.")
    report={"duration_seconds":view_frames/FPS,"video_frames":view_frames,"fps":FPS,
            "audio_seconds":float(audio["duration"]),"full_decode_passed":True,"mix":mix,
            "intro_seconds":intro/FPS,"outro_seconds":outro/FPS,
            "subscribe_seconds":sub/FPS if sub is not None else None,"pause_count":len(pauses),
            "repair_count":len(plan["repairs"]),"caption_words":len(final_words),"review_flags":flags}
    dump(deliver/"report.json",report)
    review(deliver,plan,pauses,intro,report)


def repair_master(args):
    original=args.video.resolve()
    destination=args.output.resolve()
    if original==destination:
        raise ValueError("Choose a separate output path for an audio-only repair.")
    info=probe(original)
    validate_timing(info)
    audio=stream(info,"audio")
    if not audio:
        raise ValueError("The master has no audio stream.")
    duration=float(audio.get("duration",info["format"]["duration"]))
    repairs=json.loads(args.patches.read_text(encoding="utf-8"))
    if not isinstance(repairs,list) or not repairs:
        raise ValueError("Pass a JSON array with at least one repair.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".repair-",dir=destination.parent) as dir_name:
        work=Path(dir_name)
        voice=exact_speech(original,round(duration*RATE))
        estimate=apply_repairs(voice,repairs,work)
        audio_file=work/"voice.wav"
        wavfile.write(audio_file,RATE,estimate)
        staged=work/"checked.mp4"
        ff("-i",original,"-i",audio_file,"-map","0:v:0","-map","1:a:0","-map_metadata","0",
           "-c:v","copy","-c:a","aac","-b:a","320k","-movflags","+faststart",staged)
        before=ff("-i",original,"-map","0:v:0","-c","copy","-f","hash","-")
        after=ff("-i",staged,"-map","0:v:0","-c","copy","-f","hash","-")
        amended=stream(probe(staged),"audio")
        if before!=after or not amended or abs(float(amended["duration"])-duration)>1/FPS:
            raise ValueError("Audio-only verification failed: picture packets or runtime changed.")
        ff("-xerror","-threads",4,"-i",staged,"-f","null","-")
        staged.replace(destination)
    print(f"Audio-only master verified: {destination}")


def verification(args):
    info=probe(args.video)
    v,a=stream(info,"video"),stream(info,"audio")
    if not v or not a:
        raise ValueError("Review needs picture and sound.")
    ff("-xerror","-i",args.video,"-f","null","-")
    print(f"Decode passed: {v['width']}×{v['height']}, {v['avg_frame_rate']} fps, {v['duration']} seconds.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)

    def analysis_options(p):
        p.add_argument("a_roll",type=Path)
        p.add_argument("b_roll",nargs="?",type=Path,help="Optional paired illustration or B-roll video.")
        p.add_argument("--words",type=Path,help="Aligned words on A-roll time, JSON.")
        p.add_argument("--b-offset",type=float,help="Verified B seconds minus A seconds.")
        p.add_argument("--replace-plan",action="store_true")
        p.add_argument("--skip-scene-scan",action="store_true")

    def render_options(p):
        p.add_argument("--plan",type=Path)
        p.add_argument("--font",type=Path)
        p.add_argument("--jobs",type=int,choices=range(1,9),default=2)
        p.add_argument("--edited-words",type=Path,help="Verified words on final time after audio repair.")

    for action in ("analyze","render","run"):
        p=sub.add_parser(action)
        p.add_argument("--out",type=Path,required=True)
        p.add_argument("--model",default="small",help="Local Whisper model directory or faster-whisper model name.")
        p.add_argument("--language",default=None)
        if action!="render":
            analysis_options(p)
        if action!="analyze":
            render_options(p)
    repair=sub.add_parser("repair",help="Replace time-bounded audio passages without changing picture packets.")
    repair.add_argument("video",type=Path)
    repair.add_argument("--patches",type=Path,required=True)
    repair.add_argument("--output",type=Path,required=True)
    verify=sub.add_parser("verify")
    verify.add_argument("video",type=Path)
    args=parser.parse_args()
    try:
        if args.command in ("analyze","run"):
            analyze(args)
        if args.command in ("render","run"):
            render(args)
        if args.command=="repair":
            repair_master(args)
        if args.command=="verify":
            verification(args)
    except (ValueError, OSError, KeyError) as e:
        parser.exit(2,f"Editing failed: {e}\n")


if __name__=="__main__":
    main()
