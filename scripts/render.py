#!/usr/bin/env python3
"""Render creator reels or the Sahaa branded preset."""
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

import numpy as np

from motion import motion_events
from artwork import draw_hook

RATE = 48000
FPS = 30
PAPER = '0xfaf9f4'
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
SIZES = {'16x9': (1920, 1080), '9x16': (1080, 1920)}
KINDS = ('air','paper','tap','bubble','rise','fall','logo')
WEB_FILTERS = 'highpass=f=105,lowpass=f=4700'

def run(*args, cwd=None):
    return subprocess.check_output(list(map(str,args)),cwd=cwd)

def ff(*args, cwd=None):
    return run('ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y',*args,cwd=cwd)

def probe(path):
    return json.loads(run('ffprobe','-v','error','-show_streams','-show_format','-of','json',path))

def frames(seconds):
    return round(float(seconds)*FPS)

def amplitude(db):
    return np.float32(10**(db/20))

def audio(source, start=0, duration=None, channels=1, filters=None, padded=False):
    args=['-ss',start,'-i',source,'-map','0:a:0','-vn','-ac',channels,'-ar',RATE]
    chain=[]
    if duration is not None:
        chain.append(f'atrim=duration={duration:.9f}')
    if filters:
        chain.append(filters)
    if padded:
        chain.append('apad')
        args += ['-t',f'{duration:.9f}']
    if chain:
        args += ['-af',','.join(chain)]
    return np.frombuffer(ff(*args,'-f','f32le','-'),'<f4').reshape(-1,channels).copy()

def validate(plan, base):
    info={}
    sources={}
    for key,name in plan['sources'].items():
        sources[key]=(base/name).resolve()
        info[key]=probe(sources[key])
    if 'a' not in sources:
        raise ValueError('The sources object needs a presenter video under key a.')
    def check(key,start,length,media):
        if key not in info or not any(s['codec_type']==media for s in info[key]['streams']):
            raise ValueError(f'Source {key} has no {media} stream.')
        total=float(info[key]['format']['duration'])
        if not math.isfinite(start) or start<0 or start+length>total+.045:
            raise ValueError(f'Source {key} range {start:.3f} to {start+length:.3f} is outside {total:.3f}s.')
    used=set()
    for reel in plan['reels']:
        key=reel['id']
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,55}',key) or key in used:
            raise ValueError(f'Unique lowercase reel identifier required, got {key!r}.')
        used.add(key)
        scenes=reel['scenes']
        if not scenes:
            raise ValueError(f'{key} needs at least one scene.')
        hooks = [i for i, scene in enumerate(scenes) if scene['view'] == 'hook']
        if plan['preset'] == 'sahaa':
            if hooks != [0] or not 1 <= len(scenes[0].get('lines', [])) <= 3:
                raise ValueError(f'{key} needs one illustrated opening hook with one to three lines.')
        elif hooks:
            raise ValueError('Use a presenter, B-roll, split or text card for a creator opening.')
        total=0
        for scene in scenes:
            count=frames(scene['duration'])
            if count<1:
                raise ValueError(f'{key} contains an empty scene.')
            seconds=count/FPS
            view=scene['view']
            if view not in ('a','b','split','hook','card'):
                raise ValueError(f'Unknown view {view!r}.')
            voice=scene.get('voice')
            if voice is None and view!='card':
                raise ValueError(f'{key} needs explicit narration for {view}.')
            if view=='card' and not scene.get('lines'):
                raise ValueError(f'{key} contains an empty text card.')
            if voice is not None:
                check(voice.get('source','a'),float(voice['start']),seconds,'audio')
            for visual in ('a','b'):
                if view in (visual,'split'):
                    check(visual,float(scene[visual+'_start']),seconds,'video')
            total+=seconds
        end=0
        for cap in reel['captions']:
            left,right=float(cap['start']),float(cap['end'])
            if not end-.0001<=left<right<=total+.0001 or not cap['text'].strip():
                raise ValueError(f'{key} has an empty, out-of-range or overlapping caption.')
            end=right
        for cue in reel.get('cues',[]):
            if not 0<=float(cue['at'])<total or cue['kind'] not in KINDS[:-1]:
                raise ValueError(f'{key} has an invalid SFX cue.')
    if not used:
        raise ValueError('The plan contains no reels.')
    return sources

def codec():
    return ['-c:v','libx264','-threads',3,'-preset','fast','-crf',18,'-pix_fmt','yuv420p','-r',FPS,
            '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709']

def panel(w,h,mode,focus=.5,pane=False):
    if mode=='contain':
        if pane:
            w0,h0=w-32,h-32
            return (f'scale={w0}:{h0}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
                    f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={PAPER},setsar=1')
        return (f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
                f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={PAPER},setsar=1')
    focus=max(0,min(1,float(focus)))
    return (f'scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,'
            f'crop={w}:{h}:(iw-ow)*{focus:.4f}:(ih-oh)*0.45,setsar=1')

def render_hook(scene, aspect, file, w, h, n, font):
    size='960x540' if aspect=='16x9' else '540x960'
    motifs=scene.get('motifs',['book','bubble'])
    if len(motifs)!=2:
        raise ValueError('Provide two hook motifs.')
    command=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',size,'-r',str(FPS),'-i','-',
             '-vf',f'scale={w}:{h}:flags=lanczos',*map(str,codec()),str(file)]
    proc=subprocess.Popen(command,stdin=subprocess.PIPE)
    try:
        for frame in draw_hook(n,FPS,aspect,scene['lines'],motifs,font):
            proc.stdin.write(frame)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('FFmpeg could not render the hook.')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

def ass_time(t):
    ticks=round(t*100)
    h, rest=divmod(ticks,360000)
    m, rest=divmod(rest,6000)
    s,c=divmod(rest,100)
    return f'{h}:{m:02}:{s:02}.{c:02}'

def safe_text(text):
    return str(text).replace('\\','／').replace('{','｛').replace('}','｝').replace('\n',r'\N')

def ass_doc(w,h,events,card=False):
    portrait=h>w
    font='Arial'
    size=54 if portrait else 47
    if card:
        size=50
    center=int(w*(.46 if portrait and not card else .50))
    height=int(h*(.79 if portrait else .917)) if not card else h//2
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Speech,{font},{size},&H00F8F4EF,&H0095D6F3,&H0029221E,&H0029221E,-1,0,0,0,100,100,0,0,3,13,0,5,66,{145 if portrait else 66},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows=[]
    for event in events:
        line=safe_text(event['text'])
        for phrase in event.get('emphasis',[]):
            clean=safe_text(phrase)
            if clean:
                line=line.replace(clean,r'{\c&H95D6F3&}'+clean+r'{\c&H00F8F4EF&}',1)
        y=round(float(event['y_fraction'])*h) if 'y_fraction' in event else height
        override=rf'{{\an5\pos({center},{y})\fad(60,50)}}'
        if card:
            override=rf'{{\an5\pos({center},{y})\bord0\c&H23293D&\fad(180,180)}}'
        rows.append(f"Dialogue: 0,{ass_time(float(event['start']))},{ass_time(float(event['end']))},Speech,,0,0,0,,{override}{line}")
    return header+'\n'.join(rows)+'\n'

def scene_video(scene, aspect, file, sources, w, h, n, font):
    view=scene['view']
    if view=='hook':
        return render_hook(scene,aspect,file,w,h,n,font)
    if view=='card':
        subtitle=file.with_suffix('.ass')
        subtitle.write_text(ass_doc(w,h,[{'text':'\n'.join(scene['lines']),'start':0,'end':n/FPS}],True),encoding='utf-8')
        ff('-f','lavfi','-i',f'color=c={PAPER}:s={w}x{h}:r={FPS}',
           '-vf',f'ass={subtitle.name}','-frames:v',n,*codec(),file.name,cwd=file.parent)
        return
    sides=('a','b') if view=='split' else (view,)
    args=[]
    filters=[]
    pw=w//2 if view=='split' and aspect=='16x9' else w
    ph=h//2 if view=='split' and aspect=='9x16' else h
    for index,key in enumerate(sides):
        args+=['-ss',scene[key+'_start'],'-threads',2,'-i',sources[key]]
        mode=scene.get(key+'_fit','cover' if key=='a' else 'contain')
        focus=scene.get('a_focus_'+aspect,scene.get('a_focus',.5))
        filters.append(f'[{index}:v]fps={FPS},setpts=PTS-STARTPTS,{panel(pw,ph,mode,focus,view=="split")}[p{index}]')
    if view=='split':
        stack='hstack' if aspect=='16x9' else 'vstack'
        filters.append(f'[p0][p1]{stack}[out]')
    else:
        filters.append('[p0]null[out]')
    ff(*args,'-filter_complex_threads',2,'-filter_complex',';'.join(filters),'-map','[out]','-frames:v',n,'-an',*codec(),file)
    stream=next(s for s in probe(file)['streams'] if s['codec_type']=='video')
    if int(stream.get('nb_frames',0))!=n:
        raise ValueError(f'Truncated source at scene {file.stem}. Revise the source range.')

def shot_audio(reel,sources):
    blocks=[]
    for scene in reel['scenes']:
        duration=frames(scene['duration'])/FPS
        voice=scene.get('voice')
        key,start,gain=(voice.get('source','a'),float(voice['start']),float(voice.get('gain_db',0))) if voice else (None,0,0)
        if blocks and key and blocks[-1][0]==key and abs(sum(blocks[-1][1:3])-start)<.0006 and gain==blocks[-1][3]:
            prev=blocks[-1]
            blocks[-1]=(key,prev[1],prev[2]+duration,gain)
        else:
            blocks.append((key,start,duration,gain))
    parts=[]
    for key,start,duration,gain in blocks:
        count=round(duration*RATE)
        if key is None:
            parts.append(np.zeros((count,1),np.float32))
            continue
        effect='highpass=f=68,acompressor=threshold=0.125:ratio=1.45:attack=8:release=100'
        part=audio(sources[key],start,duration,filters=effect,padded=True)[:count]
        part=np.pad(part,((0,count-len(part)),(0,0)))
        taper=min(384,len(part)//2)
        weight=np.linspace(0,1,taper,dtype=np.float32)
        if taper:
            part[:taper,0]*=weight
            part[-taper:,0]*=weight[::-1]
        parts.append(part*amplitude(gain))
    voice=np.concatenate(parts)
    rms=window_rms(voice)
    active=rms[rms>amplitude(-32)]
    if not len(active):
        raise ValueError("Narration is silent or too quiet. Check the source and voice range.")
    gain=np.clip(-15.5-20*np.log10(np.median(active)),-9,11)
    return voice*amplitude(gain)

def window_rms(samples, width=480):
    pad=(-len(samples))%width
    data=np.pad(samples,((0,pad),(0,0))).reshape(-1,width,samples.shape[1])
    return np.sqrt(np.mean(data**2,axis=(1,2)))

def activity(voice):
    rms=window_rms(voice)
    ramp=np.interp(20*np.log10(np.maximum(rms,1e-8)),[-44,-32,-23,-17],[0,.3,.8,1])
    lookahead=np.pad(ramp,(0,8))
    target=np.maximum.reduce([lookahead[i:i+len(ramp)] for i in range(9)])
    state=0
    for i,want in enumerate(target):
        state+=(want-state)*(.4 if want>state else .04)
        target[i]=state
    return np.interp(np.arange(len(voice)),480*np.arange(len(target)),target).astype('float32')

def effect(kind):
    duration={'air':.45,'paper':.30,'tap':.20,'bubble':.31,'rise':.44,'fall':.44,'logo':2.4}[kind]
    t=np.arange(round(duration*RATE))/RATE
    raw=np.zeros(len(t))
    if kind=='logo':
        for start,f,decay,weight in ((.11,349.23,.37,1),(.49,440,.36,.59),(.77,523.25,.48,.47)):
            local=np.maximum(0,t-start)
            tone=np.sin(2*np.pi*f*local)+.16*np.sin(4*np.pi*f*local)
            raw+=weight*tone*np.minimum(1,local/.023)**2*np.exp(-local/decay)
    elif kind in ('air','paper'):
        rng=np.random.default_rng(55 if kind=='air' else 56)
        spectrum=np.fft.rfft(rng.standard_normal(len(t)))
        f=np.fft.rfftfreq(len(t),1/RATE)
        response=(f/730)**2*np.exp(-(f/(1060 if kind=='air' else 1610))**2)
        raw=np.fft.irfft(spectrum*response,n=len(t))
        raw*=np.sin(np.pi*t/duration)**(2 if kind=='air' else 3)
    else:
        f,slope,decay={'tap':(375,-300,.05),'rise':(290,495,.26),'fall':(510,-565,.26),'bubble':(335,800,.13)}[kind]
        raw=np.sin(2*np.pi*(f*t+.5*slope*t*t))*np.exp(-t/decay)
    raw*=np.minimum(1,t/.035)**2*np.minimum(1,(t[-1]-t)/(.19 if kind=='logo' else .078))**2
    return (raw/np.sqrt(np.mean(raw**2))).astype(np.float32)

def add_cue(bus,timing,kind,db,pan=0):
    start=round(timing*RATE)
    sound=effect(kind)[:len(bus)-start,None]
    pan=max(-.5,min(.5,pan))
    bus[start:start+len(sound)]+=sound*amplitude(db)*np.array([1-pan,1+pan],dtype=np.float32)

def peak_db(path):
    result=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-nostats','-i',str(path),'-map','0:a:0',
                           '-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True,check=True)
    values=re.findall(r'Peak:\s*(-?[\d.]+)\s*dBFS',result.stderr.split('Summary:')[-1])
    if not values:
        raise RuntimeError('Unable to measure the encoded true peak.')
    return float(values[-1])

def soundtrack(reel,sources,logo_frames,track,file):
    narration=shot_audio(reel,sources)
    logo_start=len(narration)
    narration=np.pad(narration,((0,logo_frames*(RATE//FPS)),(0,0)))
    count=len(narration)
    drive=activity(narration)
    t=np.arange(count,dtype=np.float32)/RATE
    logo_t=logo_start/RATE
    bed=np.zeros((count,2),dtype=np.float32)
    if track is not None:
        onset=round(float(reel.get('music_start',0))*RATE)
        if not 0<=onset<len(track):
            raise ValueError('Music start is outside the track.')
        bed=track[(np.arange(count)+onset)%len(track)].copy()
        # Bound short-term piano variation while keeping its musical dynamics.
        rms=window_rms(bed)
        smooth=np.convolve(np.pad(rms,(34,34),mode='edge'),np.hanning(69)/34,mode='valid')
        quiet=np.clip(-24-20*np.log10(np.maximum(smooth,1e-8)),-5,3)
        gain=np.interp(np.arange(count),480*np.arange(len(quiet)),quiet).astype('float32')-6-4.5*drive+float(reel.get('music_db',0))
        total=count/RATE
        envelope=np.clip(t/.40,0,1)**1.4 * np.interp(t,[logo_t-1,logo_t+.30,total-1.1,total-.16],[1,.65,.40,0])
        bed*=((10**(gain/20))*envelope).astype(np.float32)[:,None]
    cues=np.zeros_like(bed)
    if logo_frames:
        add_cue(cues,.05,'air',-26.5,-.09)
    for cue in reel.get('cues',[]):
        add_cue(cues,float(cue['at']),cue['kind'],-26+float(cue.get('gain_db',0)),float(cue.get('pan',0)))
    cues*=(10**(-4.5*drive/20)).astype(np.float32)[:,None]
    if logo_frames:
        add_cue(cues,logo_t,'logo',-25)
    master=narration+bed+cues
    peak=max(float(np.max(abs(master))),1e-6)
    wav=file.with_suffix('.wav')
    def encode(scale):
        data=np.round(np.clip(master*scale,-1,1)*32767).astype('<i2')
        with wave.open(str(wav),'wb') as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(data.tobytes())
        ff('-i',wav,'-c:a','aac','-b:a','256k',file)
    scale=min(1,amplitude(-1.35)/peak)
    encode(scale)
    measured=peak_db(file)
    if measured>-1:
        encode(scale*amplitude(-1.25-measured))
        measured=peak_db(file)
    if measured>-.95:
        raise RuntimeError(f'Encoded audio peak is too high at {measured} dBTP.')
    print(f"{reel['id']} mix {measured:.1f} dBTP",flush=True)

def render_ratio(reel,aspect,sources,work,mix,destination,font,logo_frames):
    w,h=SIZES[aspect]
    work.mkdir()
    video=[]
    for index,scene in enumerate(reel['scenes']):
        file=work/f'scene-{index:03}.mp4'
        scene_video(scene,aspect,file,sources,w,h,frames(scene['duration']),font)
        video.append(file.name)
    if logo_frames:
        logo=work/'logo.mp4'
        ff('-i',ASSETS/f'logo-{aspect}.mp4','-an','-vf',f'fps={FPS},scale={w}:{h},setsar=1','-frames:v',logo_frames,*codec(),logo)
        video.append(logo.name)
    (work/'concat.txt').write_text(''.join(f"file '{name}'\n" for name in video))
    seconds = sum(frames(scene['duration']) for scene in reel['scenes']) / FPS
    motion = motion_events(reel.get('animations', []), w, h, seconds, 'Speech')
    (work/'captions.ass').write_text(ass_doc(w,h,reel['captions']) + motion,encoding='utf-8')
    staging=work/'final.mp4'
    ff('-f','concat','-safe',0,'-i','concat.txt','-i',mix,'-map','0:v:0','-map','1:a:0',
       '-filter_threads',2,'-vf','ass=captions.ass','-c:a','copy',*codec(),'-movflags','+faststart',staging.name,cwd=work)
    streams=probe(staging)['streams']
    v=next(s for s in streams if s['codec_type']=='video')
    a=next(s for s in streams if s['codec_type']=='audio')
    expected=sum(frames(scene['duration']) for scene in reel['scenes'])+logo_frames
    assert (v['width'],v['height'],v['codec_name'],v['avg_frame_rate'],int(v['nb_frames']))==(w,h,'h264','30/1',expected)
    assert a['codec_name']=='aac' and a['channels']==2
    assert abs(float(v['duration'])-float(a['duration']))<=.025
    ff('-xerror','-threads',2,'-i',staging,'-f','null','-')
    shutil.copyfile(staging,destination)
    print(f'Verified {destination}',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--reel',action='append',help='Render only these reel IDs. Repeat as needed.')
    parser.add_argument('--aspect', choices=SIZES, action='append', help='Repeat to request both formats.')
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text())
    # Original Sahaa manifests predate presets and always open with an illustrated hook.
    if 'preset' not in plan:
        reels = plan.get('reels', [])
        legacy_hooks = reels and all(r.get('scenes') and r['scenes'][0].get('view') == 'hook' for r in reels)
        plan['preset'] = 'sahaa' if legacy_hooks else 'creator'
    if plan['preset'] not in ('creator','sahaa'):
        parser.error('Unknown reel preset.')
    branded = plan['preset'] == 'sahaa'
    aspects = list(dict.fromkeys(args.aspect or (list(SIZES) if branded else ['9x16'])))
    logo_frames = frames(3.8) if branded else 0
    base=args.plan.resolve().parent
    sources=validate(plan,base)
    selected=[r for r in plan['reels'] if not args.reel or r['id'] in args.reel]
    if args.reel and {r['id'] for r in selected}!=set(args.reel):
        parser.error('At least one requested reel ID does not exist.')
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    font=str((base/plan['hook_font']).resolve()) if plan.get('hook_font') else None
    track=audio(ASSETS/'forget-me-not.ogg',channels=2,filters=WEB_FILTERS) if branded else None
    files={aspect:[] for aspect in aspects}
    for reel in selected:
        with tempfile.TemporaryDirectory(prefix='sahaa-') as tmp:
            work=Path(tmp)
            mixed=work/'mix.m4a'
            soundtrack(reel,sources,logo_frames,track,mixed)
            for aspect in aspects:
                directory=out/aspect
                directory.mkdir(exist_ok=True)
                path=directory/f"{reel['id']}.mp4"
                render_ratio(reel,aspect,sources,work/aspect,mixed,path,font,logo_frames)
                files[aspect].append(path)
    for aspect,paths in files.items():
        prefix = 'Sahaa-reels' if branded else 'Creator-reels'
        target=out/f'{prefix}-{aspect}.zip'
        with ZipFile(target,'w',compression=ZIP_STORED) as bundle:
            for path in paths:
                bundle.write(path,path.name)
            if branded:
                bundle.write(ASSETS/'CREDITS.txt','Music-credit.txt')
        with ZipFile(target) as bundle:
            if bundle.testzip() is not None:
                raise RuntimeError(f'ZIP verification failed for {target}.')
    if branded:
        shutil.copyfile(ASSETS/'CREDITS.txt',out/'Music-credit.txt')
    if (out/'Edit-plan.json').resolve()!=args.plan.resolve():
        shutil.copyfile(args.plan,out/'Edit-plan.json')

if __name__=='__main__':
    main()
