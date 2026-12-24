#!/usr/bin/env python3
"""Lay one of our renders over the reference picture of the same shot.

  python3 status/qa/overlay.py <shot> <render.png> [--ref picture] [--out file.png] [--mode all|edges|blend|split|side]
                               [--alpha .5] [--lines] [--crop x0,y0,x1,y1] [--scale 1.0] [--quiet]

<shot>    name in status/data/shots.json (the render must be made with that camera, any resolution)
--ref     reference picture. Default: $SCRATCH/photogrammetry/ref/ref_<shot>.png, already resampled into the shot frame.
          Another picture is placed into the shot's ref_rect (whole frame when there is none).
--mode    edges = reference in grey, its edges cyan, ours magenta, both = white; blend = mix; split = checker of 8 x 6 fields;
          side = side by side; all = the four together
--lines   draw plan outline and floor lines of the 10-storey building with the shot camera (yellow) on the edges picture:
          tells a wrong camera from a wrong model
--crop    part of the frame as fractions, e.g. 0.3,0.5,0.6,0.9, enlarged with --scale

Prints a table of local shifts (render minus reference, pixels of the matched frame) from tiles with enough structure.
The references show 9 upper storeys, our building has 10: above L10 only aerial_roof can match (its eye is raised by 3.80).
References are for looking only: the output contains them, so it is never written into the repository.
"""
import argparse, json, os, sys
import numpy as np, cv2
HERE=os.path.dirname(os.path.abspath(__file__)); STATUS=os.path.dirname(HERE); REPO=os.path.dirname(STATUS)
sys.path.insert(0,os.path.join(STATUS,'pipeline','lib'))
from camsolve import Cam
SCRATCH=os.environ.get('SCRATCH','/tmp/claude-0/s/725425805060/scratchpad')

def frame_of(shot,render=None):
    """matched frame in pixels: the shot's size, else the size of the render"""
    if 'size' in shot: return tuple(shot['size'])
    return (render.shape[1],render.shape[0]) if render is not None else (1600,900)

def fit_render(im,shot,size):
    """our render -> matched frame. Same vertical field of view, principal point kept; other aspect ratios are cut or padded"""
    W,H=size; h,w=im.shape[:2]; k=H/h; ppx=shot.get('pp',[.5,.5])[0]
    M=np.float32([[k,0,ppx*W-ppx*w*k+(k-1)/2],[0,k,(k-1)/2]])        # pixel centres at +0.5
    if k<.75: s=.45/k; im=cv2.GaussianBlur(im,(0,0),s)
    return cv2.warpAffine(im,M,(W,H),flags=cv2.INTER_LINEAR if k<1 else cv2.INTER_CUBIC,borderValue=(60,60,60))

def load_ref(name,shot,size,path=None):
    p=path or os.path.join(SCRATCH,'photogrammetry','ref',f'ref_{name}.png')
    if not os.path.exists(p): sys.exit(f'no reference for "{name}": {p} (give one with --ref)')
    im=cv2.imread(p); W,H=size
    if path is None: return im if im.shape[1::-1]==(W,H) else cv2.resize(im,(W,H),interpolation=cv2.INTER_AREA)
    x0,y0,x1,y1=shot.get('ref_rect',[0,0,1,1]); x0,x1,y0,y1=round(x0*W),round(x1*W),round(y0*H),round(y1*H); o=np.full((H,W,3),60,np.uint8)
    o[y0:y1,x0:x1]=cv2.resize(im,(x1-x0,y1-y0),interpolation=cv2.INTER_AREA); return o

def edges(im,q=88):
    g=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2LAB)[...,0].astype(np.float32),(0,0),1.0); gx,gy=cv2.Sobel(g,cv2.CV_32F,1,0),cv2.Sobel(g,cv2.CV_32F,0,1); m=np.hypot(gx,gy)
    lo=np.percentile(m,q); return np.clip((m-lo*.6)/(np.percentile(m,99)-lo*.6+1e-6),0,1),gx,gy

def edge_picture(ref,our):
    base=cv2.cvtColor(cv2.cvtColor(ref,cv2.COLOR_BGR2GRAY),cv2.COLOR_GRAY2BGR).astype(np.float32)*.35; a,b=edges(ref)[0][...,None],edges(our)[0][...,None]
    return np.clip(base+a*np.float32([255,255,0])+b*np.float32([255,0,255]),0,255).astype(np.uint8)

def checker(ref,our,nx=8,ny=6):
    H,W=ref.shape[:2]; yy,xx=np.mgrid[:H,:W]; return np.where((((xx*nx//W)+(yy*ny//H))%2==0)[...,None],ref,our)

def shifts(ref,our,nx=8,ny=6,limit=24):
    """local shift our-ref per tile by correlation of the gradient magnitude; tiles without structure or without a clear peak are left out"""
    H,W=ref.shape[:2]; A,B=edges(ref,80)[0],edges(our,80)[0]; tw,th=W//nx,H//ny; out=[]
    for j in range(ny):
        for i in range(nx):
            x,y=i*tw,j*th; a=A[y:y+th,x:x+tw]
            if a.mean()<.02: continue
            X0,Y0,X1,Y1=max(0,x-limit),max(0,y-limit),min(W,x+tw+limit),min(H,y+th+limit); b=B[Y0:Y1,X0:X1]
            if b.mean()<.01: continue
            r=cv2.matchTemplate(b,a,cv2.TM_CCOEFF_NORMED); _,v,_,(px,py)=cv2.minMaxLoc(r); s=r.copy(); cv2.circle(s,(px,py),6,-1,-1); second=s.max()
            if v<.25 or v-second<.03: continue
            sub=[0.,0.]
            for q,(c,n) in enumerate(((px,r.shape[1]),(py,r.shape[0]))):
                if 0<c<n-1: l,m,u=(r[py,px-1],v,r[py,px+1]) if q==0 else (r[py-1,px],v,r[py+1,px]); sub[q]=float((l-u)/(2*(l-2*m+u)+1e-9))
            out.append((i,j,px+sub[0]+X0-x,py+sub[1]+Y0-y,float(v)))
    return out

def plan_lines(im,shot,size,col=(0,255,255)):
    cam=Cam.from_shot(shot,size); d=json.load(open(os.path.join(STATUS,'data','levels.json'))); zs=[l['ffl'] for l in d['levels']]
    out=[(0,0),(71.08,.2),(60.17,27.15),(60.59,27.15),(60.59,27.56),(32.5,27.56),(32.59,39.28),(-.245,27.165)]; n=len(out)
    def seg(a,b):
        t=np.linspace(0,1,60)[:,None]; P,z=cam.project(np.array(a,float)+(np.array(b,float)-np.array(a,float))*t,depth=True)
        for i in range(59):
            if z[i]>.3 and z[i+1]>.3 and np.abs(P[i:i+2]).max()<3e4: cv2.line(im,tuple(int(round(16*v-8)) for v in P[i]),tuple(int(round(16*v-8)) for v in P[i+1]),col,1,cv2.LINE_AA,4)
    for i in range(n):
        a,b=out[i],out[(i+1)%n]; m=((a[0]+b[0])/2,(a[1]+b[1])/2)
        if (cam.eye[0]-m[0])*(b[1]-a[1])+(cam.eye[1]-m[1])*(a[0]-b[0])<=0: continue      # seen from behind
        for z in zs: seg((*a,z),(*b,z))
        for p in (a,b): seg((*p,0),(*p,zs[-1]))
    return im

def label(im,t):
    (w,h),_=cv2.getTextSize(t,cv2.FONT_HERSHEY_SIMPLEX,.6,1); cv2.rectangle(im,(4,4),(w+18,h+20),(0,0,0),-1); cv2.putText(im,t,(10,h+11),cv2.FONT_HERSHEY_SIMPLEX,.6,(255,255,255),1,cv2.LINE_AA); return im

def main():
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('shot'); ap.add_argument('render'); ap.add_argument('--ref'); ap.add_argument('--out'); ap.add_argument('--mode',default='all',choices=['all','edges','blend','split','side']); ap.add_argument('--alpha',type=float,default=.5)
    ap.add_argument('--lines',action='store_true'); ap.add_argument('--crop'); ap.add_argument('--scale',type=float,default=1.0); ap.add_argument('--quiet',action='store_true'); a=ap.parse_args()
    S=json.load(open(os.path.join(STATUS,'data','shots.json')))
    if a.shot not in S or a.shot.startswith('_'): sys.exit('unknown shot; have: '+' '.join(k for k in S if k[0]!='_'))
    out=os.path.realpath(a.out or os.path.join(SCRATCH,'photogrammetry',f'qa_{a.shot}.png'))
    if out.startswith(os.path.realpath(REPO)+os.sep): sys.exit('the overlay contains the reference picture: write it outside the repository (default $SCRATCH/photogrammetry/)')
    our=cv2.imread(a.render)
    if our is None: sys.exit('cannot read '+a.render)
    shot=S[a.shot]; size=frame_of(shot,our); asp=our.shape[1]/our.shape[0]
    if abs(asp*size[1]/size[0]-1)>.01: print(f'note: render aspect {asp:.3f}, shot {size[0]/size[1]:.3f}: aligned at the principal point, sides cut or padded')
    ref,our=load_ref(a.shot,shot,size,a.ref),fit_render(our,shot,size)
    if not a.quiet:
        T=shifts(ref,our); print(f'{a.shot}: local shifts render - reference, pixels of {size[0]}x{size[1]} (column,row of 8x6 tiles)')
        for i,j,dx,dy,v in T: print(f'  tile {i},{j}  dx {dx:+6.2f}  dy {dy:+6.2f}  match {v:.2f}')
        if T: q=np.array(T); print(f'  median dx {np.median(q[:,2]):+.2f} dy {np.median(q[:,3]):+.2f}, spread {np.percentile(np.hypot(q[:,2]-np.median(q[:,2]),q[:,3]-np.median(q[:,3])),70):.2f} (70 %), {len(T)} tiles')
        else: print('  no tile with enough common structure')
    E=edge_picture(ref,our); E=plan_lines(E,shot,size) if a.lines else E; B=cv2.addWeighted(ref,1-a.alpha,our,a.alpha,0); C=checker(ref,our)
    P={'edges':[(E,'reference cyan, ours magenta')],'blend':[(B,'blend')],'split':[(C,'checker, first field = reference')],'side':[(ref,'reference'),(our,'ours')]}; P['all']=P['side']+P['blend']+P['edges']; P=P[a.mode]
    if a.crop: x0,y0,x1,y1=[float(v) for v in a.crop.split(',')]; W,H=size; P=[(i[int(y0*H):int(y1*H),int(x0*W):int(x1*W)],t) for i,t in P]
    if a.scale!=1: P=[(cv2.resize(i,None,fx=a.scale,fy=a.scale,interpolation=cv2.INTER_CUBIC if a.scale>1 else cv2.INTER_AREA),t) for i,t in P]
    P=[label(i.copy(),t) for i,t in P]; im=P[0] if len(P)==1 else np.hstack(P) if len(P)==2 else np.vstack([np.hstack(P[:2]),np.hstack(P[2:])])
    os.makedirs(os.path.dirname(out),exist_ok=True); cv2.imwrite(out,im); print('wrote',out,im.shape[1],'x',im.shape[0])
if __name__=='__main__': main()
