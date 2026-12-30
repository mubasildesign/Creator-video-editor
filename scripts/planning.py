"""Audio alignment, word timing and timeline compilation."""
from collections import Counter
import json

import numpy as np
from scipy import signal

from media import FPS, decode, frame, ff, probe, scene_changes, stream, validate_timing, video_frames


def alignment(a, b):
    """Convention: B time equals A time plus offset. Report drift across windows."""
    def features(path):
        samples = decode(path, 4000, 1).ravel()
        n = len(samples)//40
        x = samples[:n*40].reshape(-1,40)
        rms = np.sqrt(np.mean(x*x,axis=1))
        return np.log10(rms+4e-5)
    x, y = features(a), features(b)
    observations=[]
    for n in np.unique(np.linspace(15,max(15,len(x)-415),min(15,max(2,len(x)//400))).astype(int)):
        template=x[n:n+400]
        if len(template)<200 or template.std()<.15:
            continue
        t=template-template.mean()
        # Search the entire candidate to account for slates, pre-roll and different container starts.
        if len(y)<len(t):
            continue
        dot=signal.correlate(y,t,mode="valid",method="fft")
        v=np.r_[0,np.cumsum(y)]
        vv=np.r_[0,np.cumsum(y*y)]
        variance=vv[len(t):]-vv[:-len(t)]-(v[len(t):]-v[:-len(t)])**2/len(t)
        score=dot/(np.sqrt(np.maximum(variance,1e-9))*np.linalg.norm(t))
        arg=int(np.argmax(score))
        runner=score.copy()
        runner[max(0,arg-20):arg+21]=-1
        second=runner.max()
        if score[arg]>=.64 and score[arg]-second>=.07:
            observations.append({"a_seconds":n/100,"offset_seconds":(arg-n)/100,"correlation":round(float(score[arg]),3)})
    if not observations:
        return {"trusted":False,"observations":[]}
    buckets=Counter(round(v["offset_seconds"]*20) for v in observations)
    bucket,count=buckets.most_common(1)[0]
    agreeing=[v for v in observations if abs(v["offset_seconds"]-bucket/20)<=.045]
    long=len(x)>1200
    trusted=len(agreeing)>=2 and len(agreeing)>=.78*len(observations) and (
        not long or agreeing[-1]["a_seconds"]-agreeing[0]["a_seconds"]>min(len(x)/100*.24,65))
    offset=round(float(np.median([v["offset_seconds"] for v in agreeing]))*FPS)/FPS
    return {"trusted":bool(trusted),"offset_seconds":offset,"observations":observations}


def normalize_words(items,duration):
    words=[]
    for item in sorted(items,key=lambda item:float(item["start"])):
        word=str(item.get("word",item.get("text",""))).strip()
        start=max(0.,float(item["start"]))
        end=min(duration,float(item["end"]))
        if words:
            start=max(start,words[-1]["end"])
        if word and start<end:
            words.append({"word":word,"start":round(start,6),"end":round(end,6)})
    return words


def transcribe(path,model,language,work,duration):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise ValueError("Install requirements.txt for local Whisper or pass pre-aligned --words.") from e
    audio=work/"asr.wav"
    ff("-i",path,"-map","0:a:0","-vn","-ar",16000,"-ac",1,audio)
    engine=WhisperModel(model,device="cpu",compute_type="int8")
    segments,_=engine.transcribe(str(audio),language=language,word_timestamps=True,
                                 vad_filter=True,condition_on_previous_text=False)
    return normalize_words(
        [dict(word=w.word,start=w.start,end=w.end) for s in segments for w in (s.words or [])],
        duration)


def auto_windows(total,lo,hi,scenes):
    ready=[]
    def add(start,end,layout):
        start=max(lo+frame(.65),start)
        end=min(hi-frame(.65),end)
        if end-start>=frame(2.2) and not any(start<b+FPS and end>a-FPS for a,b,_ in ready):
            ready.append((start,end,layout))
    for t in scenes:
        n=frame(t)
        add(n-frame(2.3),n+frame(2.8),"B")
    if total>=30*FPS:
        for p in (.18,.41,.65,.83):
            n=round(total*p)
            add(n,n+frame(min(12,total/FPS*.07)),"B" if p in (.18,.83) else "split")
    return sorted(ready)


def build(a,b,work,word_file,model,language,offset_override,analyze_scenes):
    ai=probe(a)
    bi=probe(b) if b else None
    validate_timing(ai)
    if bi:
        validate_timing(bi)
    if not stream(ai,"audio"):
        raise ValueError("The A-roll must contain narration audio.")
    an,bn=video_frames(ai),video_frames(bi) if bi else 0
    if bi is None:
        if offset_override is not None:
            raise ValueError("--b-offset requires a B-roll file.")
        sync={"trusted":False,"observations":[],"reason":"Single-source edit."}
    elif offset_override is not None:
        sync={"trusted":True,"offset_seconds":offset_override,"observations":[],"manual":True}
    elif stream(bi,"audio"):
        sync=alignment(a,b)
    else:
        sync={"trusted":False,"observations":[],"reason":"B-roll has no audio."}
    offset=frame(sync.get("offset_seconds",0))
    scenes=scene_changes(a) if analyze_scenes else []
    windows=auto_windows(an,max(0,-offset),min(an,bn-offset),scenes) if sync["trusted"] else []
    if word_file:
        words=normalize_words(json.loads(word_file.read_text()),an/FPS)
    else:
        words=transcribe(a,model,language,work,an/FPS)
    if not words:
        raise ValueError("No timed narration detected. Check the A-roll or supply --words.")
    (work/"words.json").write_text(json.dumps(words,ensure_ascii=False,indent=2))
    pauses=[]
    analysis_audio=decode(a,8000,1).ravel() if windows else None
    for left,right in zip(words,words[1:]):
        if right["start"]-left["end"]<1.18:
            continue
        a_frame=frame(left["end"]+.28)
        b_frame=frame(right["start"]-.25)
        if b_frame-a_frame>=frame(.38) and any(s+frame(.55)<a_frame<b_frame<e-frame(.55) and role=="B" for s,e,role in windows):
            x=analysis_audio[round(a_frame*8000/FPS):round(b_frame*8000/FPS)]
            n=len(x)//160
            if n and np.percentile(np.sqrt(np.mean(x[:n*160].reshape(n,160)**2,axis=1)),80)<=10**(-31/20):
                pauses.append([a_frame/FPS,b_frame/FPS])
    return {
        "schema":1,"a_roll":str(a),"b_roll":str(b) if b else None,"a_frames":an,"b_frames":bn,
        "sync":sync,"detected_a_cuts":scenes,
        "shots":[{"start":s/FPS,"end":e/FPS,"layout":role} for s,e,role in windows],
        "pauses":pauses,"dissolve_seconds":.34,"repairs":[],"cues":[],"narration_gain":[],
        "animations":[], "music":bool(b),"music_gain_db":0,"effects_gain_db":0,"subscribe":bool(b),"logo":None,
        "intro_seconds":3.2,"outro_seconds":0,
    }


def compile_timeline(plan,words):
    """Jobs use A's frame grid and include all retained frames once."""
    total=plan["a_frames"]
    offset=frame(plan["sync"].get("offset_seconds",0))
    half=max(0,frame(plan["dissolve_seconds"])//2)
    if half>FPS:
        raise ValueError("Dissolves must be two seconds or shorter.")
    windows=[]
    last=0
    for shot in sorted(plan["shots"],key=lambda x:x["start"]):
        a,b=frame(shot["start"]),frame(shot["end"])
        kind=shot["layout"]
        if kind not in ("B","split") or not (last<=a-half<a+half+1<=b-half<b+half+1<=total+1):
            raise ValueError(f"Invalid, overlapping or too-short shot: {shot}")
        if not plan["sync"]["trusted"] or a-half+offset<0 or b+half+offset>plan["b_frames"]:
            raise ValueError(f"Shot falls outside confirmed B-roll bounds: {shot}")
        windows.append((a,b,kind))
        last=b+half
    jobs=[]
    cur=0
    def append(a,b,k,bridge=None):
        if a<b:
            jobs.append((a,b,k,bridge))
    for a,b,kind in windows:
        append(cur,a-half,("A",))
        append(a-half,a+half,("A",kind))
        append(a+half,b-half,(kind,))
        append(b-half,b+half,(kind,"A"))
        cur=b+half
    append(cur,total,("A",))
    pauses=sorted((frame(a),frame(b)) for a,b in plan["pauses"])
    previous=-1
    for a,b in pauses:
        if a<=previous or b<=a or any(w["end"]>a/FPS and w["start"]<b/FPS for w in words):
            raise ValueError(f"Pause overlaps words or another trim at {a/FPS:.2f}s")
        k=next((i for i,(s,e,role,bridge) in enumerate(jobs) if s<=a-4 and b+4<=e and role==("B",)),None)
        if k is None:
            raise ValueError(f"Use full animation around the pause at {a/FPS:.2f}s.")
        s,e,_,_=jobs[k]
        jobs[k:k+1]=[(s,a-4,("B",),None),(a-4,a+4,("B","B"),b-4),(b+4,e,("B",),None)]
        jobs=[j for j in jobs if j[0]<j[1]]
        previous=b
    n=total-sum(b-a for a,b in pauses)
    if sum(b-a for a,b,_,_ in jobs)!=n:
        raise ValueError("Compiled picture duration differs from pause edit duration")
    return jobs,pauses,n


def output_time(source,pauses,intro=0):
    """Map seconds on A to seconds in output, snapping removed points to their join."""
    return intro+source-sum(max(0,min(source,b/FPS)-a/FPS) for a,b in pauses)
