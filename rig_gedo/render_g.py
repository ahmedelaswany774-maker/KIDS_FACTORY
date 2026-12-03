import cv2, numpy as np, json, math, os, wave, sys
from PIL import Image, ImageDraw, ImageFilter
H=W=1254; FPS=24
body=Image.open('body.png').convert('RGBA'); armL=Image.open('arm_L.png').convert('RGBA'); armR=Image.open('arm_R.png').convert('RGBA')
mouths={c:Image.open(f'M/jaddo_mouth_{c}.png').convert('RGBA') for c in 'ABCDEFGH'}
EYES=[(496,414),(735,412)]
bb=np.array(body)
# blink: fill lens area with skin tone sampled above the eye, add closed-lid arc
skin=tuple(int(v) for v in bb[300:320,560:600,:3].reshape(-1,3).mean(0)); print(skin)
def blink_img(level):
    im=body.copy(); d=ImageDraw.Draw(im,'RGBA')
    for ex,ey in EYES:
        r=52; cov=int(2*r*level)
        lay=Image.new('RGBA',(W,H),(0,0,0,0)); ld=ImageDraw.Draw(lay)
        ld.ellipse([ex-r,ey-r,ex+r,ey-r+cov],fill=skin+(255,))
        if level>=0.95: ld.arc([ex-48,ey-30,ex+48,ey+22],25,155,fill=(70,40,30,255),width=6)
        # clip lid to eye ellipse area
        m=Image.new('L',(W,H),0); ImageDraw.Draw(m).ellipse([ex-r,ey-r,ex+r,ey+r],fill=255)
        a=np.array(lay)[...,3]*(np.array(m)/255.0); lay.putalpha(Image.fromarray(a.astype('uint8')))
        im.alpha_composite(lay)
    return im
cache={}
def face(shape,bl):
    k=(shape,bl)
    if k in cache: return cache[k]
    im=blink_img(bl) if bl else body.copy()
    im.alpha_composite(armR); im.alpha_composite(armL)
    im.alpha_composite(mouths['A' if shape in 'AX' else shape])
    cache[k]=im; return im
# head split
hm=np.zeros((H,W),np.float32); hm[:640,:]=1; hm=cv2.GaussianBlur(hm,(0,0),6)
def split(im):
    a=np.array(im).astype(np.float32)[...,3]
    hd=im.copy(); hd.putalpha(Image.fromarray((a*hm).astype('uint8')))
    bd=im.copy(); bd.putalpha(Image.fromarray((a*(1-hm)).astype('uint8')))
    return hd,bd
sc0=0.50
_w=wave.open('line.wav'); sr=_w.getframerate(); x=np.frombuffer(_w.readframes(_w.getnframes()),np.int16).astype(float)
N=int(len(x)/sr*FPS); R=np.array([np.sqrt(np.mean(x[int(i/FPS*sr):int((i+1)/FPS*sr)]**2)+1e-9) for i in range(N)]); mxr=R.max()
env=np.convolve(R/mxr,np.ones(7)/7,mode='same')
cues=json.load(open('line.json'))['mouthCues']
def shape_at(t):
    for c in cues:
        if c['start']<=t<c['end']: return c['value']
    return 'X'
def gated(i):
    sh=shape_at((max(i-1,0)+.5)/FPS); r=R[i]/mxr
    if r<0.06: return 'A'
    if sh in 'XH': sh='A' if r<0.12 else 'B'
    if r<0.2 and sh=='D': sh='C'
    if r<0.12 and sh in 'CEG': sh='B'
    return sh
SH=[gated(i) for i in range(N)]
OW,OH=1280,720
bg=np.zeros((OH,OW,3),np.uint8)
for y in range(OH):
    t=y/OH
    c=np.array([235,205,150])*(1-t)+np.array([250,235,200])*t if t<0.62 else np.array([95,170,90])*(1-(t-0.62)/0.38)+np.array([60,130,70])*((t-0.62)/0.38)
    bg[y,:]=c
bgp=Image.fromarray(cv2.cvtColor(cv2.GaussianBlur(bg,(0,0),2),cv2.COLOR_BGR2RGB)).convert('RGBA')
shadow=Image.new('RGBA',(OW,OH),(0,0,0,0)); ImageDraw.Draw(shadow).ellipse([OW//2-170,OH-135,OW//2+170,OH-95],fill=(20,60,30,110)); shadow=shadow.filter(ImageFilter.GaussianBlur(10))
blink_times=[1.6,4.4,7.3,10.2]
os.makedirs('fr',exist_ok=True)
A,B=int(sys.argv[1]),int(sys.argv[2])
for i in range(A,min(B,N)):
    t=i/FPS; sh=SH[i]; e=float(env[i]); spk=e>0.08
    bt=[(t-b0)/0.14 for b0 in blink_times if b0<=t<b0+0.14]
    lv=0 if not bt else (0.5 if bt[0]<0.33 else 1.0 if bt[0]<0.66 else 0.5)
    blk=lv
    hd,bd=split(face(sh,blk))
    amp=1.0 if spk else 0.3
    nod=amp*(2.2*math.sin(2*math.pi*t/1.7)+1.0*math.sin(2*math.pi*t/0.9)) + (2.5*min(1,e*2.5) if spk else 0)*math.sin(2*math.pi*t/0.6)*0.4
    tilt=amp*1.8*math.sin(2*math.pi*t/3.1)
    sc=sc0*(1+0.008*math.sin(2*math.pi*t/2.8)); w=h=int(W*sc)
    hd=hd.resize((w,h),Image.LANCZOS).rotate(nod*0.6+tilt,resample=Image.BICUBIC,center=(620*sc,640*sc))
    comp=bd.resize((w,h),Image.LANCZOS); comp.alpha_composite(hd)
    sway=amp*0.9*math.sin(2*math.pi*t/3.4)
    g=comp.rotate(sway,resample=Image.BICUBIC,center=(w//2,int(h*0.95)))
    fr=bgp.copy(); fr.alpha_composite(shadow)
    fr.alpha_composite(g,(OW//2-w//2,int(OH-70-h*0.95)))
    fr.convert('RGB').save(f'fr/f{i:04d}.png')
json.dump({'shapes':SH},open('shapes.json','w')); print('done',N)
