"""Frame-indexed logo and small subscribe animation."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import numpy as np

from media import FPS, ff


def font_path():
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "/usr/local/share/fonts/DejaVuSans-Bold.ttf"):
        if Path(path).is_file():
            return path
    raise ValueError("Install DejaVu Sans Bold or provide a TrueType font with --font.")


def ease(x):
    u=max(0,min(1,x))
    return u*u*(3-2*u)


def logo_clip(path,frames,kind,work):
    original=Image.open(path).convert("RGBA")
    if not original.getbbox():
        raise ValueError("Logo is fully transparent")
    art=original.crop(original.getbbox())
    art.thumbnail((1120,460),Image.Resampling.LANCZOS)
    w,h=art.size
    alpha=np.array(art.getchannel("A"),dtype=np.float32)
    folder=work/("logo-"+kind)
    folder.mkdir(exist_ok=True)
    for i in range(frames):
        progress=i/max(1,frames-1)
        if kind=="intro":
            front=ease((progress-.06)/.55)*1.14
            opacity=np.clip((front-np.arange(w)/w)/.14,0,1)
        else:
            opacity=ease(progress/.18)*(1-ease((progress-.78)/.22))
        frame=Image.new("RGBA",(1920,1080),"#faf9f4")
        layer=art.copy()
        layer.putalpha(Image.fromarray(np.rint(alpha*opacity).astype(np.uint8)))
        frame.alpha_composite(layer,((1920-w)//2,(1080-h)//2))
        frame.convert("RGB").save(folder/f"{i:04}.png",compress_level=2)
    out=folder.with_suffix(".mp4")
    ff("-framerate",FPS,"-i",folder/"%04d.png","-an","-frames:v",frames,
       "-vf","scale=out_color_matrix=bt709,setsar=1,format=yuv420p","-c:v","libx264","-threads",3,
       "-preset","veryfast","-crf",16,"-pix_fmt","yuv420p","-color_primaries","bt709",
       "-color_trc","bt709","-colorspace","bt709","-video_track_timescale",15360,out)
    return out


def subscribe(work,font):
    folder=work/"subscribe"
    folder.mkdir(exist_ok=True)
    typeface=ImageFont.truetype(font,28)
    for i in range(120):
        t=i/FPS
        plate=Image.new("RGBA",(352,112))
        d=ImageDraw.Draw(plate)
        active=t>=1.02
        rung=t>=1.98
        d.rounded_rectangle((12,13,319,83),radius=18,fill="#fff8ee",outline="#dcc9b3",width=2)
        d.rounded_rectangle((21,22,246,74),radius=11,fill="#e1e9df" if active else "#ad4035")
        d.text((133,48),"Subscribed" if active else "Subscribe",font=typeface,
               anchor="mm",fill="#355342" if active else "#fff9f2")
        d.rounded_rectangle((253,22,310,74),radius=11,fill="#f5d79f" if rung else "#efe3d4")
        x=282+round(3*np.sin((t-1.98)*36)*max(0,1-(t-1.98)/.32)) if rung else 282
        d.arc((x-10,33,x+10,58),180,360,fill="#734514",width=3)
        d.line([(x-10,45),(x-12,57),(x+12,57),(x+10,45)],fill="#734514",width=3,joint="curve")
        d.arc((x-4,56,x+4,64),0,180,fill="#734514",width=3)
        if 1.98<t<2.46:
            d.arc((x-20,29,x+20,67),133,213,fill="#87541d",width=2)
            d.arc((x-20,29,x+20,67),-30,40,fill="#87541d",width=2)
        if .55<=t<2.50:
            cx=round(82+42*ease((t-.55)/.42)+154*ease((t-1.31)/.55))
            cy=round(74-26*ease((t-.55)/.42)+4*ease((t-2.19)/.24))
            dy=2 if 1.02<=t<1.10 or 1.98<=t<2.06 else 0
            d.polygon([(cx,cy+dy),(cx+1,cy+22+dy),(cx+7,cy+16+dy),
                       (cx+14,cy+25+dy),(cx+17,cy+23+dy),(cx+11,cy+14+dy),(cx+20,cy+13+dy)],
                      fill="white",outline="#30251e")
        alpha=ease(t/.33)*(1-ease((t-3.55)/.38))
        plate.putalpha(plate.getchannel("A").point(lambda a: round(a*alpha)))
        out=Image.new("RGBA",plate.size)
        out.alpha_composite(plate,(0,round(7*(1-alpha))))
        out.save(folder/f"{i:04}.png")
    return folder
