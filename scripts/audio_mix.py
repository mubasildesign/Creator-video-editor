"""Matched narration repairs, an original music bed and speech-aware cue mix."""
from pathlib import Path

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile

from media import FPS, RATE, SPF, decode, ff, frame
from planning import output_time


def block_rms(x):
    return float(np.sqrt(np.mean(np.square(x),dtype=np.float64)))


def exact_speech(path,n):
    speech=decode(path)
    return np.pad(speech[:n],((0,max(0,n-len(speech))),(0,0))).copy()


def apply_repairs(voice,repairs,work):
    previous=0
    for i,r in enumerate(sorted(repairs,key=lambda e:e["start"])):
        start,end=(round(r[k]*RATE) for k in ("start","end"))
        if not previous<=start<end<=len(voice) or end-start<.15*RATE:
            raise ValueError(f"Invalid audio repair at {r['start']}s")
        path=Path(r["path"])
        source=decode(path,channels=1).ravel()
        left,right=(round(float(r.get(k,fallback))*RATE) for k,fallback in
                    (("take_start",0),("take_end",len(source)/RATE)))
        if not 0<=left<right<=len(source):
            raise ValueError(f"Invalid take bounds for {path}")
        take=source[left:right]
        tempo=len(take)/(end-start)
        if not .66<=tempo<=1.5:
            raise ValueError("Retake speed is outside 0.66–1.5×. Edit a larger matching clause.")
        old=voice[start:end]
        # Match the broad spectral envelope, rather than the individual phonemes.
        f,p=signal.welch(old.mean(axis=1),RATE,nperseg=2048)
        _,q=signal.welch(take,RATE,nperseg=2048)
        difference=10*np.log10((p+1e-10)/(q+1e-10))
        curve=ndimage.gaussian_filter1d(difference,13)
        curve-=np.median(curve[(f>250)&(f<4000)])
        curve=np.clip(curve,-4.5,4.5)
        ir=signal.firwin2(513,f,10**(curve/20),fs=RATE)
        take=signal.fftconvolve(take,ir,mode="same")
        gain=np.clip(block_rms(old)/(block_rms(take)+1e-8),.4,2.5)
        take=np.clip(take*gain,-.86,.86)
        wave=work/f"repair-{i}.wav"
        wavfile.write(wave,RATE,take.astype(np.float32))
        result=np.frombuffer(ff("-i",wave,"-af",f"atempo={tempo:.8f}","-f","f32le","-"),dtype="<f4")
        result=np.pad(result[:end-start],(0,max(0,end-start-len(result))))
        fade=min(round(.045*RATE),len(result)//4)
        weights=np.ones_like(result)
        weights[:fade]=np.sin(np.linspace(0,np.pi/2,fade))**2
        weights[-fade:]=weights[:fade][::-1]
        voice[start:end]=old*(1-weights[:,None])+result[:,None]*weights[:,None]
        previous=end
    return voice


def remove_pauses(voice,pauses):
    chunks=[]
    left=0
    fade=384
    for a,b in [*pauses,(len(voice)//SPF,len(voice)//SPF)]:
        chunk=voice[left:a*SPF].copy()
        r=min(fade,len(chunk)//2)
        if r and left:
            chunk[:r]*=np.linspace(0,1,r)[:,None]
        if r and a*SPF<len(voice):
            chunk[-r:]*=np.linspace(1,0,r)[:,None]
        chunks.append(chunk)
        left=b*SPF
    return np.concatenate(chunks)


def make_mix(voice,plan,pauses,intro,subscribe_frame):
    # At 24 kHz the generated instrumentation is still comfortably band limited.
    fs=24000
    n=len(voice)//2
    bed=np.zeros((n,2),np.float32)
    effects=np.zeros_like(bed)
    def put(bus,at,sound,pan=0):
        start=round(at*fs)
        count=min(n-start,len(sound))
        if start<0 or count<=0:
            return
        angle=(pan+1)*np.pi/4
        bus[start:start+count]+=sound[:count,None]*np.array([np.cos(angle),np.sin(angle)])
    def note(midi,length,amount,pad=False):
        t=np.arange(round(length*fs))/fs
        phase=2*np.pi*440*2**((midi-69)/12)*t
        envelope=(1-np.exp(-t/(.7 if pad else .025)))*np.clip((length-t)/(.7 if pad else .26),0,1)**2
        if not pad:
            envelope*=np.exp(-1.35*t)
        return amount*envelope*(np.sin(phase)+.15*np.sin(2.002*phase)*np.exp(-2*t))
    if plan["music"]:
        progression=((45,54,57,64),(43,55,59,66),(47,54,57,62),(45,52,57,64),
                     (42,54,57,62),(43,55,59,64),(40,55,59,66),(45,52,57,64))
        for j,t in enumerate(np.arange(.16,n/fs,3.35)):
            chord=progression[j%len(progression)]
            for k,midi in enumerate(chord[:3]):
                put(bed,t,note(midi,4.5,.23 if k==0 else .15,True),(-.12,.14,.25)[k])
            put(bed,t+.12,note(chord[2],2.2,.45),-.15)
            if j%4!=2:
                put(bed,t+1.26,note(chord[3],1.9,.39),.21)
            if j%6 in (1,3,4):
                put(bed,t+2.42,note(chord[2]+12,1.5,.19),.07)
    cues=[(output_time(c["time"],pauses,intro/FPS),c["kind"]) for c in plan["cues"]]
    if not plan.get("sound_effects",True):
        cues=[]
    elif not cues:
        if intro:
            cues.append((min(1.7,intro/FPS*.6),"soft"))
        for shot in plan["shots"]:
            if shot["layout"]=="split":
                t=output_time(shot["start"],pauses,intro/FPS)
                if not cues or t-cues[-1][0]>15:
                    cues.append((t,"soft"))
    if subscribe_frame is not None and plan.get("sound_effects",True):
        cues.extend(((subscribe_frame/FPS+1.02,"tap"),(subscribe_frame/FPS+1.98,"bell")))
    for t,kind in cues:
        levels={"soft":(408,.36,-30),"tap":(380,.15,-27),"bell":(660,.6,-28)}
        if kind not in levels:
            raise ValueError(f"Unsupported sound cue {kind}")
        freq,length,db=levels[kind]
        u=np.arange(round(length*fs))/fs
        effect=np.sin(2*np.pi*freq*u)*(1-np.exp(-u/.012))*np.exp(-u/(length*.21))
        effect*=np.clip((length-u)/.04,0,1)
        put(effects,t,effect*10**((db+plan["effects_gain_db"])/20),.16)
    levels=np.sqrt(np.mean(voice.reshape(-1,SPF,2)**2,axis=(1,2),dtype=np.float64))
    activity=np.clip((20*np.log10(levels+1e-8)+45)/20,0,1)
    ahead=ndimage.maximum_filter1d(activity,9,origin=-2)
    duck=np.empty_like(ahead)
    last=0
    for i,v in enumerate(ahead):
        k=.55 if v>last else .96
        last=k*last+(1-k)*v
        duck[i]=last
    clock=np.arange(n)/fs
    dynamic=np.interp(clock,np.arange(len(ahead))/FPS,duck)
    fade=np.minimum(np.minimum(clock/.32,(n/fs-clock)/1.18),1)
    strength=.030/(block_rms(bed)+1e-8) if plan["music"] else 0
    extra=bed*(strength*10**((plan["music_gain_db"]-7*dynamic)/20)*fade)[:,None]
    extra+=effects*(1-.20*dynamic)[:,None]
    mixed=voice.copy()
    ratios=[]
    # Resample in bounded blocks with overlap to avoid edge clicks at block joins.
    for a in range(0,n,fs*4):
        b=min(a+fs*4,n)
        lo=max(0,a-32)
        hi=min(n,b+32)
        up=signal.resample_poly(extra[lo:hi],2,1,axis=0)[(a-lo)*2:(b-lo)*2]
        x=voice[a*2:b*2]
        mixed[a*2:b*2]+=up
        if block_rms(x)>.025 and block_rms(up)>.00005:
            ratios.append(20*np.log10(block_rms(x)/(block_rms(up)+1e-8)))
    peak=float(np.max(np.abs(mixed)))
    gain=1 if peak<=.92 else .92/peak
    if gain<1:
        mixed*=gain
    return mixed, {
        "music":plan["music"],"sound_cues":[{"seconds":round(t,3),"kind":kind} for t,kind in sorted(cues)],
        "typical_dialogue_over_added_db":round(float(np.median(ratios)),1) if ratios else None,
        "pcm_peak_dbfs":round(20*np.log10(max(peak*gain,1e-8)),2),
        "headroom_trim_db":round(20*np.log10(gain),2),
    }
