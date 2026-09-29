import json,math,collections,statistics,cv2,numpy as np
s=json.load(open('scored.json',encoding='utf-8'))
fc=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
rows=[]
for x in s:
    im=cv2.imread('hq/%s.jpg'%x['id'])
    if im is None: continue
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV); g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    H,S,V=hsv[...,0].astype(int),hsv[...,1].astype(int),hsv[...,2].astype(int)
    faces=fc.detectMultiScale(g,1.1,5,minSize=(24,24))
    fa=max([w*h for (a,b,w,h) in faces],default=0)/(g.shape[0]*g.shape[1])
    red=((H<8)|(H>170))&(S>150)&(V>120); yel=(H>20)&(H<35)&(S>150)&(V>150)
    # text proxy: fraction of high-contrast near-white/yellow pixels with strong edges in bands
    e=cv2.Canny(g,100,200)
    f=dict(bright=V.mean(),sat=S.mean(),contrast=g.std(),nfaces=len(faces),face_area=fa,red=red.mean(),yellow=yel.mean(),edges=e.mean()/255)
    x['img']=f; rows.append(x)
by=collections.defaultdict(list)
for x in rows: by[x['ch']].append(x)
def spearman(a,b):
    ra=np.argsort(np.argsort(a)); rb=np.argsort(np.argsort(b)); return np.corrcoef(ra,rb)[0,1]
for k in rows[0]['img']:
    rs=[]
    for ch,v in by.items():
        if len(v)<30: continue
        rs.append(spearman([y['img'][k] for y in v],[y['lscore'] for y in v]))
    print(f"{k:11s} median within-channel rho={statistics.median(rs):+.3f}  range {min(rs):+.2f}..{max(rs):+.2f}  positive in {sum(r>0 for r in rs)}/{len(rs)}")
# how different are channel templates? between-channel variance of features vs within
json.dump([{k:x[k] for k in ('id','ch','views','lscore','title','img')} for x in rows],open('imgfeat.json','w',encoding='utf-8'))
