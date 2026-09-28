"""Fixed packaging compositions. These functions never edit video or choose cuts."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "assets/fonts/Anton-Regular.ttf"
MOORE_REFERENCE = ROOT / "assets/reference/short_cover_moore.png"
COVER_LAYOUT = "moore_large_faces_white_red_v1"


def choose_frame(candidates, judge_crop):
    """Reject bilateral blinks and reading poses before judging sharpness."""
    tool_dir=str(ROOT/'tools')
    if tool_dir not in sys.path:sys.path.insert(0,tool_dir)
    import expression
    from PIL import ImageFilter,ImageStat
    w,h,x,y=map(int,judge_crop.removeprefix('crop=').split(':'))
    ranked=[]
    for path in candidates:
        with Image.open(path) as raw:
            tile=raw.crop((x,y,x+w,y+h)).convert('RGB')
        faces=expression.blendshapes(np.asarray(tile)[:,:,::-1].copy())
        if not faces:continue
        face=max(faces,key=lambda f:f['box'][2]*f['box'][3]);shapes=face['shapes']
        if expression.eyes_shut(shapes) or shapes.get('_headDown',0)>.45:continue
        sharp=ImageStat.Stat(tile.convert('L').filter(ImageFilter.FIND_EDGES)).stddev[0]
        ranked.append((expression.penalty(shapes),-sharp,path))
    if not ranked:raise ValueError('No open-eye, forward-facing Boyd frame; choose a different source moment')
    return min(ranked,key=lambda row:row[:2])[2]


def subject_face(image: Image.Image, role: str) -> tuple[float, float, float, float]:
    """Reuse the local identity detector; refuse distant-face geometric guesses."""
    tool_dir = str(ROOT / "tools")
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    import identity
    rows = identity.faces_in(np.asarray(image.convert('RGB'))[:, :, ::-1].copy(), score=.6)
    faces = [tuple(map(float, row[:4])) for row in rows
             if .06 < (row[0] + row[2]/2)/image.width < .94]
    if not faces:
        raise ValueError(f"Packaging needs a measured {role} face; choose another source frame")
    faces.sort(key=lambda f: f[2]*f[3], reverse=True)
    # The defendant stands at the left lectern; counsel is the other large face.
    return min(faces[:2], key=lambda f: f[0]) if role == 'defendant' else faces[0]


def closeup(image: Image.Image, face, size: tuple[int, int], fraction=.46):
    x,y,w,h = face
    height = min(image.height, h/fraction)
    width = height*size[0]/size[1]
    if width > image.width:
        width=image.width; height=width*size[1]/size[0]
    left=max(0,min(image.width-width,x+w/2-width/2))
    top=max(0,min(image.height-height,y+h/2-height*.47))
    box=(round(left),round(top),round(left+width),round(top+height))
    plate=image.crop(box).resize(size,Image.Resampling.LANCZOS)
    face_box=((x-left)*size[0]/width,(y-top)*size[1]/height,
              (x+w-left)*size[0]/width,(y+h-top)*size[1]/height)
    if face_box[3]-face_box[1] < size[1]*.38:
        raise ValueError('Packaging face too small for the locked closeup layout')
    return plate,face_box


def words(canvas, text, box, yellow=(), *, max_size=190, color='white', min_size=52, font_path=FONT):
    """One fitted line with an explicit minimum size, never paragraph wrapping."""
    d=ImageDraw.Draw(canvas);tokens=text.upper().split();yellow={w.upper() for w in yellow}
    x0,y0,x1,y1=box
    for size in range(max_size,min_size-1,-1):
        font=ImageFont.truetype(str(font_path),size);stroke=max(3,round(size*.045))
        widths=[d.textlength(w,font=font) for w in tokens];space=d.textlength(' ',font=font)
        width=sum(widths)+space*(len(tokens)-1)
        bb=d.textbbox((0,0),text.upper(),font=font,stroke_width=stroke)
        if width+stroke*2 <= x1-x0 and bb[3]-bb[1] <= y1-y0:break
    else:raise ValueError('Packaging text cannot fit at a phone-readable size')
    x=x0+(x1-x0-width)/2;y=y0+(y1-y0-(bb[3]-bb[1]))/2-bb[1]
    for token,width in zip(tokens,widths):
        d.text((x,y),token,font=font,fill='#FFFF00' if token in yellow else color,
               stroke_width=stroke,stroke_fill='black')
        x+=width+space
    return {'text':text,'font_px':size,'lines':1,'box':list(box)}


def arrow(canvas, start, tip, width=17):
    dx,dy=tip[0]-start[0],tip[1]-start[1];length=math.hypot(dx,dy)
    ux,uy=dx/length,dy/length;nx,ny=-uy,ux
    neck=(tip[0]-width*3.5*ux,tip[1]-width*3.5*uy)
    points=[(start[0]+nx*width,start[1]+ny*width),(neck[0]+nx*width,neck[1]+ny*width),
            (neck[0]+nx*width*2.5,neck[1]+ny*width*2.5),tip,
            (neck[0]-nx*width*2.5,neck[1]-ny*width*2.5),(neck[0]-nx*width,neck[1]-ny*width),
            (start[0]-nx*width,start[1]-ny*width)]
    ImageDraw.Draw(canvas).polygon(points,fill='#FF2020',outline='black',width=4)


def landscape(label, defendant, boyd, faces, pair):
    canvas=Image.new('RGB',(1280,720),'#111318');d=ImageDraw.Draw(canvas)
    face_boxes={}
    if label=='A':
        for role,im,x in [('defendant',defendant,0),('boyd',boyd,640)]:
            plate,box=closeup(im,faces[role],(640,720),.46)
            shift=round(max(0,box[3]-550))
            canvas.paste(plate,(x,-shift))
            face_boxes[role]=[box[0]+x,box[1]-shift,box[2]+x,box[3]-shift]
        d.rectangle((0,575,1280,720),fill='#101114')
        type_info=words(canvas,pair['thumbnail_text'],(30,582,1250,704),pair['thumbnail_yellow_words'],max_size=124,min_size=65)
        f=face_boxes['defendant'];tip=(max(30,f[0]-12),min(520,f[3]+25))
        arrow(canvas,(35,max(70,tip[1]-140)),tip)
    elif label=='B':
        plate,box=closeup(defendant,faces['defendant'],(690,720),.49);canvas.paste(plate,(590,0))
        face_boxes['defendant']=[box[0]+590,box[1],box[2]+590,box[3]]
        plate,box=closeup(boyd,faces['boyd'],(570,330),.5);canvas.paste(plate,(0,0))
        face_boxes['boyd']=list(box)
        tokens=pair['thumbnail_text'].split()
        lines=[' '.join(tokens[i:i+2]) for i in range(0,len(tokens),2)]
        band=360/len(lines)
        type_info=[words(canvas,line,(22,345+i*band,570,345+(i+1)*band),
                         pair['thumbnail_yellow_words'],max_size=126,min_size=60) for i,line in enumerate(lines)]
        f=face_boxes['defendant'];arrow(canvas,(495,230),(max(620,f[0]-15),min(335,f[1]+35)),18)
    elif label=='C':
        plate,box=closeup(defendant,faces['defendant'],(940,570),.48);canvas.paste(plate,(0,150))
        face_boxes['defendant']=[box[0],box[1]+150,box[2],box[3]+150]
        plate,box=closeup(boyd,faces['boyd'],(350,430),.48);canvas.paste(plate,(915,275))
        face_boxes['boyd']=[box[0]+915,box[1]+275,box[2]+915,box[3]+275]
        d.rectangle((910,270,1269,709),outline='white',width=5)
        d.rectangle((0,0,1280,150),fill='#DA101D')
        type_info=words(canvas,pair['thumbnail_text'],(42,10,1238,140),max_size=135,min_size=85)
    else:raise ValueError(label)
    return canvas,{'face_boxes':face_boxes,'type':type_info,'arrow_on_defendant':label in ('A','B'),
                   'banner_only':label=='C','sentence_context':label=='B'}


def cover(defendant, boyd, faces, text):
    if not 2 <= len(text.split()) <=4:raise ValueError('Moore cover requires a 2-4 word stamp')
    canvas=Image.new('RGB',(1080,1920));boxes={}
    for role,im,y in [('boyd',boyd,0),('defendant',defendant,960)]:
        plate,box=closeup(im,faces[role],(1080,960),.44)
        shift=round(max(0,box[3]-690)) if role=='boyd' else 0
        canvas.paste(plate,(0,y-shift))
        boxes[role]=[box[0],box[1]+y-shift,box[2],box[3]+y-shift]
    d=ImageDraw.Draw(canvas);d.rectangle((0,710,1080,1120),fill='#111111')
    tokens=text.upper().split();split=max(1,len(tokens)//2)
    lines=[' '.join(tokens[:split]),' '.join(tokens[split:])]
    wide_font=Path('C:/Windows/Fonts/ariblk.ttf')
    if not wide_font.exists():wide_font=FONT
    type_info=[words(canvas,line,(30,710+i*205,1050,915+i*205),max_size=290,
                     color='white' if i==0 else '#FF1010',min_size=140,font_path=wide_font) for i,line in enumerate(lines)]
    f=boxes['defendant']
    cx=(f[0]+f[2])/2;cy=(f[1]+f[3])/2+35
    rx=max(1080*.325,(f[2]-f[0])/2+80);ry=max(rx*.90,(f[3]-f[1]+220)/2)
    ring=(max(24,cx-rx),max(1135,cy-ry),min(1056,cx+rx),min(1840,cy+ry))
    d.ellipse(ring,outline='black',width=23);d.ellipse(tuple(v+(4 if i<2 else -4) for i,v in enumerate(ring)),outline='#FF1010',width=14)
    # Same curved pointer used in the approved Moore reference.
    curve=[]
    for i in range(41):
        t=i/40
        curve.append(((1-t)**2*275+2*(1-t)*t*20+t*t*150,
                      (1-t)**2*50+2*(1-t)*t*150+t*t*620))
    d.line(curve,fill='black',width=66,joint='curve');d.line(curve,fill='#FF1010',width=54,joint='curve')
    arrow(canvas,curve[-5],(175,660),27)
    return canvas,{'layout':COVER_LAYOUT,'reference':str(MOORE_REFERENCE),'face_boxes':boxes,
                   'type':type_info,'stamp_words':len(tokens),'judge_top':True}
