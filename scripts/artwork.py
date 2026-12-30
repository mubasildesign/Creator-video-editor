"""Draw the Sahaa hook as a frame sequence for the local FFmpeg renderer."""
from pathlib import Path
import math

from PIL import Image, ImageDraw, ImageFont

PAPER = '#fbf5e9'
INK = '#3d2923'
ACCENT = '#a84b32'

def find_font(serif):
    choices = (
        ('/System/Library/Fonts/Supplemental/Georgia Bold.ttf', 'DejaVuSerif-Bold.ttf')
        if serif else ('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 'DejaVuSans-Bold.ttf')
    )
    for path in choices:
        try:
            ImageFont.truetype(path, 30)
            return path
        except OSError:
            pass
    raise RuntimeError('Install Georgia or DejaVu Serif and Sans, or supply hook_font in the timeline.')

def sticker(canvas, point, radius, kind, color):
    x,y = point
    r = radius
    d = ImageDraw.Draw(canvas)
    def places(values):
        return tuple(round((x if i%2==0 else y) + value*r) for i,value in enumerate(values))
    def ellipse(box, fill, outline=None, width=.028):
        d.ellipse(places(box), fill=fill, outline=outline, width=max(1,round(width*r)))
    def line(points, fill=INK, width=.038):
        d.line([places(point) for point in points], fill=fill, width=max(1,round(width*r)),joint='curve')
    def arc(box, a, b, width=.042):
        d.arc(places(box), a,b, fill=INK,width=max(1,round(width*r)))
    ellipse((-1,-1,1,1),color)
    if kind=='baby':
        ellipse((-.54,.07,.52,.72),'#83aeb0',INK)
        line([(-.38,.40),(.20,.67),(.43,.45)])
        ellipse((-.57,-.53,.55,.46),'#efb689',INK)
        for sign in (-1,1):
            ellipse((.17*sign-.027,-.04,.17*sign+.027,.014),INK)
            ellipse((.31*sign-.08,.07,.31*sign+.08,.16),'#df8b74')
        arc((-.13,.01,.12,.22),10,170)
        arc((-.14,-.62,.17,-.34),270,114,.033)
    elif kind=='ear':
        arc((-.29,-.46,.40,.43),165,533,.060)
        arc((-.13,-.27,.23,.17),170,440)
        line([(.35,.08),(.20,.29),(.15,.50),(-.02,.55),(-.15,.45)])
    elif kind=='book':
        for sign in (-1,1):
            line([(0,-.28),(.41*sign,-.40),(.50*sign,-.33),(.50*sign,.30),(.35*sign,.25),(0,.35),(0,-.28)])
            for h in [-.12,.03,.16]:
                line([(.12*sign,h),(.34*sign,h-.05)],'#a84b32',.028)
    elif kind=='tv':
        d.rounded_rectangle(places((-.50,-.28,.48,.38)),radius=max(1,round(.10*r)),fill='#f7d5b3',outline=INK,width=max(1,round(.034*r)))
        line([(-.20,-.52),(0,-.29),(.20,-.52)])
        line([(-.32,.16),(-.08,-.11)],'#a84b32')
        line([(.02,.16),(.26,-.11)],'#a84b32')
    elif kind=='wave':
        line([(-.53,.05),(-.36,.05),(-.24,-.25),(-.07,.34),(.10,-.34),(.25,.14),(.37,-.08),(.53,-.08)])
    elif kind=='letters':
        for i,(dx,dy) in enumerate([(-.25,-.13),(.23,.20)]):
            d.rounded_rectangle(places((dx-.21,dy-.22,dx+.21,dy+.22)),radius=max(1,round(.08*r)), fill=('#f9d0a6','#a9c7bf')[i],outline=INK,width=max(1,round(.034*r)))
            line([(dx-.08,dy+.11),(dx,dy-.10),(dx+.08,dy+.11)])
            line([(dx-.05,dy+.04),(dx+.05,dy+.04)])
    else:
        for dx,dy,s in [(-.24,.11,.26),(.21,-.20,.19),(.30,.31,.12)]:
            ellipse((dx-s,dy-s,dx+s,dy+s),'#b5d5cb',INK)
            arc((dx-.55*s,dy-.58*s,dx+.36*s,dy+.46*s),184,277,.023)

def draw_hook(frames, fps, aspect, lines, motifs, font_path=None):
    w,h=(960,540) if aspect=='16x9' else (540,960)
    font_path=font_path or find_font(True)
    probe=ImageDraw.Draw(Image.new('RGB',(1,1)))
    size=58 if aspect=='16x9' else 55
    limit=w*(.57 if aspect=='16x9' else .79)
    while size>25:
        font=ImageFont.truetype(font_path,size)
        if max(probe.textlength(line,font=font) for line in lines)<=limit:
            break
        size-=1
    if max(probe.textlength(line,font=font) for line in lines)>limit:
        raise ValueError('Hook text is too long. Split or shorten the hook lines.')
    if aspect=='16x9':
        objects=[(.16,.48,.123,'baby','#f4dfc7'),(.842,.40,.088,motifs[0],'#e1e9d8'),(.815,.72,.058,motifs[1],'#f4ded1')]
    else:
        objects=[(.49,.244,.123,'baby','#f4dfc7'),(.19,.665,.083,motifs[0],'#e1e9d8'),(.78,.687,.078,motifs[1],'#f4ded1')]
    for i in range(frames):
        time=i/fps
        paper=Image.new('RGB',(w,h),PAPER)
        d=ImageDraw.Draw(paper)
        for x,y in [(.09,.22),(.91,.23),(.12,.74),(.88,.76),(.37,.14),(.61,.82)]:
            xx,yy=x*w,y*h
            d.ellipse((xx-2,yy-2,xx+2,yy+2),fill='#d9a181')
        for j,(x,y,r,kind,color) in enumerate(objects):
            drift=3*math.sin(time*2+j*.8)
            sticker(paper,(x*w,y*h+drift),r*min(w,h),kind,color)
        text_layer=paper.copy()
        text_draw=ImageDraw.Draw(text_layer)
        line_height=size*1.11
        for j,line in enumerate(lines):
            rise=8*math.exp(-10*time)
            y=h*.48+(j-(len(lines)-1)/2)*line_height+rise
            text_draw.text((w/2,y),line,fill=ACCENT if j==len(lines)-1 and len(lines)>1 else INK,font=font,anchor='mm')
        yield Image.blend(paper,text_layer,min(1,.44+time*3.75)).tobytes()
