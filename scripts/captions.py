"""Create an ASS caption rail and an equivalent plain SRT sidecar."""
from functools import lru_cache
from pathlib import Path


NORMAL = r'{\c&HFCFCF9&}'
ACTIVE = r'{\c&H9EDCF4&}'
PEAK = r'{\c&H86D2FF&\fscx100\fscy100\t(0,94,\fscx105\fscy105)\t(94,165,\fscx100\fscy100)}'
RESET = r'{\fscx100\fscy100}'
EMPHASIS = set()
BREAK_BAD = {'a','an','the','of','to','and','in','from','for','has','is','just','but','their','your','or','so','that','at','by','as','than','own','all','you’re',"you're"}
START_BAD = {'is','has','are','was','were','be','to','of','at','in','on'}
END_MARKS = ('.','!','?')
HONORIFICS = {"dr", "mr", "mrs", "ms", "prof"}


HEADER = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes
WrapStyle: 2
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,46,&H00FCFCF9,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''


def text(words):
    return ' '.join(word['word'] for word in words)


def lexical(word):
    return word['word'].lower().strip('“”"!?.,:;')


def sentence_end(word):
    value=word['word'].rstrip('”"')
    return value.endswith(END_MARKS) and value not in {'Dr.','Mr.','Mrs.'}



def protected_boundaries(words):
    blocked = {i+1 for i, word in enumerate(words[:-1]) if lexical(word) in HONORIFICS}
    return blocked


def phrase_groups(words):
    blocked = protected_boundaries(words)
    @lru_cache(maxsize=None)
    def choose(start):
        if start == len(words):
            return 0, start
        best = (float('inf'), start+1)
        for end in range(start+1,min(start+11,len(words))+1):
            block=words[start:end]
            count=end-start
            length=len(text(block))
            duration=block[-1]['end']-block[0]['start']
            if count>1 and (length>57 or duration>4.7):
                break
            if end in blocked:
                continue
            last=block[-1]
            next_word=words[end] if end<len(words) else None
            gap=(next_word['start']-last['end']) if next_word else 1
            weight = 2 + max(0, 1.15-duration)*2 + max(0,duration-3.0)*1.2
            weight += max(0,length/max(duration+0.22,0.5)-20)*0.12
            weight += 3.3 if count<3 else 0
            weight += 4.5 if lexical(last) in BREAK_BAD else 0
            weight += 1.7 if next_word and lexical(next_word) in START_BAD else 0
            weight += 1.8 * sum(sentence_end(w) for w in block[:-1])
            weight += 2.7 * sum(b['start']-a['end']>0.58 for a,b in zip(block,block[1:]))
            if sentence_end(last):
                weight -= 1.7
            elif last['word'].endswith((',',':')):
                weight -= 0.8
            weight -= 1 if gap>0.4 else 0
            rest,_=choose(end)
            if weight+rest < best[0]:
                best=(weight+rest,end)
        return best

    # Pre-fill from the end so the cache does not rely on deep recursive calls.
    for i in reversed(range(len(words))):
        choose(i)
    cursor=0
    while cursor<len(words):
        _,end=choose(cursor)
        yield words[cursor:end]
        cursor=end


def clock(t, srt=False):
    factor=1000 if srt else 100
    units=max(0,round(t*factor))
    sec,sub=divmod(units,factor)
    mins,sec=divmod(sec,60)
    hrs,mins=divmod(mins,60)
    return f'{hrs:02}:{mins:02}:{sec:02},{sub:03}' if srt else f'{hrs}:{mins:02}:{sec:02}.{sub:02}'


def event(layer,start,end,line):
    if clock(start)==clock(end):
        return ''
    return f'Dialogue: {layer},{clock(start)},{clock(end)},Caption,,0,0,0,,{line}\n'


def pill(width):
    x=round((1920-width-58)/2)
    y=979
    right=1920-x
    bottom=y+68
    r=16
    path=f'm {x+r} {y} l {right-r} {y} b {right-7} {y} {right} {y+7} {right} {y+r} l {right} {bottom-r} b {right} {bottom-7} {right-7} {bottom} {right-r} {bottom} l {x+r} {bottom} b {x+7} {bottom} {x} {bottom-7} {x} {bottom-r} l {x} {y+r} b {x} {y+7} {x+7} {y} {x+r} {y}'
    return r'{\an7\pos(0,0)\p1\c&H282522&\alpha&H1A&}' + path


def sidecar_line(group):
    line=text(group)
    if len(line)<=44:
        return line
    candidates=[]
    blocked = protected_boundaries(group)
    for i in range(1,len(group)):
        if i in blocked:
            continue
        first,second=text(group[:i]),text(group[i:])
        if max(len(first),len(second))>44:
            continue
        cost=abs(len(first)-len(second))
        cost+=12 if lexical(group[i-1]) in BREAK_BAD else 0
        cost-=8 if first.endswith((',',':','?','!','.')) else 0
        candidates.append((cost,first+'\n'+second))
    return min(candidates)[1] if candidates else line


def export(words, output, font, duration):
    events=[HEADER]
    subtitles=[]
    groups=list(phrase_groups(words))
    for i,group in enumerate(groups):
        line=text(group)
        start=max(0,group[0]['start']-0.035)
        latest=(groups[i+1][0]['start']-0.035) if i+1<len(groups) else duration
        end=min(latest,max(start+0.68,group[-1]['end']+0.17))
        if end<=start:
            continue
        width=min(1600,font.getlength(line))
        events.append(event(0,start,end,pill(width)))
        prefix=r'{\an5\pos(960,1012)}'
        cuts=sorted({start,end,*[max(start,min(end,w[key])) for w in group for key in ('start','end')]})
        for left,right in zip(cuts,cuts[1:]):
            t=(left+right)/2
            runs=[]
            for word in group:
                safe=word['word'].replace('\\','⧵').replace('{','❴').replace('}','❵')
                if word['start']<=t<word['end']:
                    accent=PEAK if lexical(word) in EMPHASIS and right-left>=0.18 else ACTIVE
                    runs.append(accent+safe+RESET)
                else:
                    runs.append(NORMAL+safe)
            events.append(event(1,left,right,prefix+' '.join(runs)))
        srtline=sidecar_line(group)
        subtitles.append(f'{i+1}\n{clock(start,True)} --> {clock(end,True)}\n{srtline}\n')
    (output/'captions.ass').write_text(''.join(events))
    (output/'captions.srt').write_text('\n'.join(subtitles))
    print(f'{len(groups)} cues from {len(words)} timed words')

