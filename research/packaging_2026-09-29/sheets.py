import json
from PIL import Image,ImageDraw,ImageFont
sel=json.load(open('sel.json',encoding='utf-8'))
f=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',18)
fs=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',11)
for n,x in enumerate(sel): x['n']=n
json.dump(sel,open('sel.json','w',encoding='utf-8'),indent=0)
W,H=640,360
def sheet(items,name):
    im=Image.new('RGB',(2*W+10,3*(H+30)),'white');d=ImageDraw.Draw(im)
    for k,x in enumerate(items):
        t=Image.open('th/%s.jpg'%x['id']).convert('RGB').resize((W,H))
        cx,cy=(k%2)*(W+10),(k//2)*(H+30)
        im.paste(t,(cx,cy))
        d.text((cx,cy+H+4),f"#{x['n']} {x['grp']} {x['ch']} {x['views']:,} x{x['lscore']:.1f}",fill='black',font=f)
    im.save(name,quality=88)
for i in range(0,len(sel),6): sheet(sel[i:i+6],'sheet_%02d.jpg'%(i//6))
# small sheets: 168x94 grid 6x5
w,h=168,94
for i in range(0,len(sel),30):
    items=sel[i:i+30]
    im=Image.new('RGB',(6*(w+8),5*(h+16)),(15,15,15));d=ImageDraw.Draw(im)
    for k,x in enumerate(items):
        t=Image.open('th/%s.jpg'%x['id']).convert('RGB').resize((w,h),Image.LANCZOS)
        cx,cy=(k%6)*(w+8),(k//6)*(h+16)
        im.paste(t,(cx,cy)); d.text((cx,cy+h+2),f"#{x['n']} {x['grp']}",fill='white',font=fs)
    im.save('small_%d.png'%(i//30))
