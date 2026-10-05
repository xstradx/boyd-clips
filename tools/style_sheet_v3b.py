"""Bounded v3b graphics correction; reuse v3 drawing assets without changing v3."""
import json, math, subprocess, hashlib
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import style_sheet_v3 as v
OUT=v.ROOT/'out/review/style_sheet_v3b'
SIZE=(1920,1080)
NAMES=['charge','stakes','fact','section_tab','ruling_stamp','what_happened_next','ttt_bug']

def slip(n, progress=1):
    if n==2:
        p=v.blank(570,192)
        v.txt(p,'THE STATE IS ASKING:',(30,27),42)
        b=v.txt(p,'10 YEARS',(66,100),60)
        x0,y0,x1,y1=b; cx,cy=(x0+x1)/2,(y0+y1)/2
        rx,ry=(x1-x0)/2+25,(y1-y0)/2+15
        d=ImageDraw.Draw(p)
        if progress>0:
            d.arc((cx-rx,cy-ry,cx+rx,cy+ry),-90,-90+357*progress,fill=v.RED,width=7)
        if progress>.28:
            d.arc((cx-rx+3,cy-ry-2,cx+rx+5,cy+ry-1),8,8+109*min(1,(progress-.28)/.72),fill=v.RED+(155,),width=3)
    elif n==5:
        p=v.blank(550,238)
        ink=Image.new('RGBA',p.size); d=ImageDraw.Draw(ink)
        d.rectangle((23,27,524,202),outline=v.RED,width=6)
        d.rectangle((31,35,516,194),outline=v.RED,width=2)
        v.txt(ink,'SENTENCED',(72,57),62,v.RED)
        v.txt(ink,'5 YEARS PRISON',(56,137),50,v.RED)
        rng=np.random.default_rng(705)
        coarse=Image.fromarray(rng.integers(45,255,(16,37),dtype=np.uint8)).resize(p.size,Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(2))
        pressure=.55+.45*np.asarray(coarse)/255
        a=np.array(ink.getchannel('A'),dtype=float)
        interior=np.asarray(ink.getchannel('A').filter(ImageFilter.MinFilter(3)))/255
        pressure*=.75+.25*interior
        pressure*=rng.uniform(.85,1,a.shape)
        pressure[rng.random(a.shape)<.12]=0
        # Small irregular voids produce visible broken contact, not uniform noise.
        holes=Image.new('L',p.size,255); hd=ImageDraw.Draw(holes)
        for _ in range(130):
            x=int(rng.integers(20,530));y=int(rng.integers(25,205));r=int(rng.integers(1,4))
            hd.ellipse((x,y,x+r*2,y+r),fill=int(rng.integers(0,100)))
        ink.putalpha(Image.fromarray((a*pressure*np.asarray(holes)/255).astype('uint8')))
        p.alpha_composite(ink.rotate(-2.4,Image.Resampling.BICUBIC))
    else: p=v.card(n)
    if n!=7:p=p.resize((round(p.width*.85),round(p.height*.85)),Image.Resampling.LANCZOS)
    return p.rotate(.6 if n==6 else (0 if n in (4,7) else 1.5),Image.Resampling.BICUBIC,expand=True)

@lru_cache(None)
def fixed(n):return slip(n)

def layer(n,progress=1,slide=1,scale=1,shake=0):
    p=slip(n,progress) if n==2 and progress<1 else fixed(n)
    if scale!=1:p=p.resize((round(p.width*scale),round(p.height*scale)),Image.Resampling.LANCZOS)
    x,y=(1720,62) if n==7 else (80,870-p.height)
    x=round(x-(1-slide)*(p.width+x+35)+shake)
    # All lower-third paper and shadows finish above the caption lane at y=900.
    lay=Image.new('RGBA',SIZE)
    pad=Image.new('RGBA',(p.width+48,p.height+48));pad.alpha_composite(p,(24,24))
    v.shadow(lay,pad,(x-24,y-24),blur=7,off=(3,5),strength=115)
    return lay

def composite(base,n,**kw):return Image.alpha_composite(base.convert('RGBA'),layer(n,**kw)).convert('RGB')

def run(args):subprocess.run(['ffmpeg','-v','error','-nostdin','-y']+args,check=True,timeout=180)

def main():
    OUT.mkdir(exist_ok=True,parents=True)
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__).with_name('style_sheet_v3.py'),*v.OUT.glob('*.png')]}
    # The clean opening is already a house composition. Crop its defendant panel
    # to 16:9, excluding the split and background faces below the shot.
    v.extract(v.HOUSE,0,OUT/'source_opening.png')
    defendant=Image.open(OUT/'source_opening.png').crop((0,0,920,518)).resize(SIZE,Image.Resampling.LANCZOS).convert('RGB')
    v.extract(v.HOUSE,39,OUT/'source_boyd_captioned.png')
    boyd=Image.open(OUT/'source_boyd_captioned.png').crop((70,0,1138,601)).resize(SIZE,Image.Resampling.LANCZOS).convert('RGB')
    split=Image.open(OUT/'source_opening.png').resize(SIZE,Image.Resampling.LANCZOS).convert('RGB')
    for name,im in [('defendant',defendant),('boyd',boyd),('split',split)]:im.save(OUT/f'SOURCE_{name}.png')
    items=[]
    for n,name in enumerate(NAMES,1):
        base=defendant if n in (1,3) else (split if n==7 else boyd)
        im=composite(base,n);im.save(OUT/f'{n}_{name}.png')
        im.resize((400,225),Image.Resampling.LANCZOS).save(OUT/f'{n}_{name}_phone.png')
        items.append((f'{n} / {name.replace("_"," ")}',im))
        # Exact preservation of the entire bottom caption lane and principal faces.
        if n!=7:
            assert np.array_equal(np.array(im)[900:1001],np.array(base)[900:1001])
            box=(740,160,1190,690) if base is defendant else (880,100,1650,650)
            assert np.array_equal(np.array(im.crop(box)),np.array(base.crop(box)))
    v.contact(items,OUT/'SHEET.jpg',960,2,'TTT / HOUSE PAPER / V3B')
    v.contact(items,OUT/'PHONE_CHECK.jpg',400,2,'TTT / HOUSE PAPER / V3B')
    # Real moving footage, with its original audio. Retain existing subtitles.
    run(['-i',str(v.HOUSE),'-filter_complex',
      '[0:v]trim=start=0:end=5,setpts=PTS-STARTPTS[v0];[0:a]atrim=start=0:end=5,asetpts=PTS-STARTPTS[a0];'
      '[0:v]trim=start=35:end=40,setpts=PTS-STARTPTS[v1];[0:a]atrim=start=35:end=40,asetpts=PTS-STARTPTS[a1];'
      '[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a];[v]scale=1920:1080,fps=30[out]',
      '-map','[out]','-map','[a]','-c:v','libx264','-crf','16','-preset','fast','-c:a','aac','-b:a','192k',str(OUT/'motion_source.mp4')])
    dec=subprocess.Popen(['ffmpeg','-v','error','-i',str(OUT/'motion_source.mp4'),'-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
    enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-',
        '-i',str(OUT/'motion_source.mp4'),'-map','0:v','-map','1:a','-c:v','libx264','-crf','17','-preset','fast','-pix_fmt','yuv420p','-c:a','copy','-frames:v','300','-movflags','+faststart',str(OUT/'motion_test.mp4')],stdin=subprocess.PIPE)
    for frame in range(300):
        data=dec.stdout.read(1920*1080*3);assert len(data)==1920*1080*3
        im=Image.frombytes('RGB',SIZE,data);t=frame/30
        if .3<=t<4.75:
            s=v.ease(min(1,(t-.3)/.45)) if t<.75 else 1-v.ease(max(0,(t-4.3)/.45))
            im=composite(im,2,progress=max(0,min(1,(t-.75)/.55)),slide=s)
        if t>=6:
            age=t-6;sc=1+.32*(1-v.ease(min(1,age/.18)))
            shake=5*math.sin(age*95)*max(0,1-age/.36)
            im=composite(im,5,scale=sc,shake=shake)
        enc.stdin.write(im.tobytes())
    dec.stdout.close();enc.stdin.close();assert dec.wait()==0;assert enc.wait()==0
    frames=[]
    for t in [.4,.8,1.1,2.5,4.5,5.5,6.03,6.15,6.4,8.5,9.5]:
        p=OUT/f'motion_{t:05.2f}s.png';v.extract(OUT/'motion_test.mp4',t,p)
        frames.append((f'{t:.2f}s',Image.open(p).convert('RGB')))
    v.contact(frames,OUT/'MOTION_CHECK.jpg',400,3,'V3B / EXTRACTED MP4 FRAMES')
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items())
    meta={'source':str(v.HOUSE),'stills':{'defendant_crop':[0,0,920,518],'boyd_crop':[70,0,1138,601],'split_seconds':0,'boyd_seconds':39},
      'motion_source_ranges_seconds':[[0,5],[35,40]],'size':SIZE,'fps':30,'frames':300,'paper_scale_from_v3':.85,'caption_safe_lane':[900,1000],
      'sample_wording_not_verified_case_claims':True,'v3_hashes_unchanged':True}
    (OUT/'MANIFEST.json').write_text(json.dumps(meta,indent=2))
    (OUT/'README.md').write_text('''# House graphics v3b\n\nSeven single-version design samples; wording is inherited v3 sample copy, not verified case facts.\nFull-screen backgrounds come from the approved sneaker opening. The defendant panel at 0s is cropped to a tight 16:9 single; Boyd at 39s is cropped above existing captions. The bug uses the clean opening split.\n\nPaper slips are 85% of v3 dimensions, bottom-left, ending at y=870 with shadows clear of the y=900-1000 caption lane. Courier Bold, house paper, red marks, follow-up paper and tiny bug are retained. Stamp ink has spatial pressure variation, broken coverage, faded edges and rotation.\n\nMotion: 0-5s then 35-40s of the approved opening, source audio retained. Slip slides in 0.30-0.75s; ellipse draws 0.75-1.30s; completed slip holds three seconds; exit 4.30-4.75s. Stamp lands at 6s, scales down in 180ms, settles with a brief shake and holds to 10s. Existing captions remain in the clip; the existing Boyd label finishes before the stamp lands.\n\nRebuild: `python tools/style_sheet_v3b.py`. V3 and production code remain unchanged.\n''',encoding='utf-8')
    print('Rendered seven stills, phone copies, sheets and 300-frame motion_test.mp4; v3 hashes unchanged.')
if __name__=='__main__':main()


