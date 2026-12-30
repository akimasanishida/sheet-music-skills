"""recheck_accidentals.py <score.yaml> <folder for contact sheets>: is the accidental printed that each transcribed note implies?
verify compares heights only, so a sharp that carries on, a key signature of a transposing part or a wrong sign passes it.
Look through the contact sheets (note = middle right of each tile, bar state after <): most of the first two lists are signs the detector missed."""
import sys,re; import numpy as np, cv2
from collections import defaultdict, Counter
from scipy import ndimage as ndi
from scoremidi import notation, verify; from scoremidi.common import load_score, staff_map, dia_of, transpose_dia_at, load_json
from scoremidi.analyze import measures, detected, systems_order, clef_at, CLEF_TOP
from scoremidi.raster.heads import staff_pos
sc=load_score(sys.argv[1]); pc=notation.load(sc.transcription); T=measures(sc); O=systems_order(sc); det=detected(sc,('filled','hollow'),T,O)
IM={};ST={}
def comps(p):
    if p not in IM: IM[p]=(cv2.imread(str(sc.page_dir(p)/'page.png'),0)<128).astype(np.int32); ST[p]=load_json(sc.page_dir(p)/'staves.json')
    return IM[p]
def ypos(s,x,pos):
    lo,hi=0,6799
    for _ in range(16):
        mid=(lo+hi)/2; lo,hi=(mid,hi) if staff_pos(s,x,mid)<pos else (lo,mid)
    return lo
def acc(p,x,y,far):
    im=comps(p); y0=int(y)-75; y1=int(y)+75; x0=int(x)-(80 if far else 52); x1=int(x)-15
    if y0<0 or x0<0: return False
    a=im[y0:y1,x0:x1]; hit=0
    for c in range(a.shape[1]):
        d=np.diff(np.r_[0,a[:,c],0]); u=np.flatnonzero(d==1); v=np.flatnonzero(d==-1)
        for i,j in zip(u,v):
            if 25<=j-i<=62 and -22<=(i+j)/2-75<=13: hit+=1
    return hit>=2
SEMI=dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11); L='CDEFGAB'
def midi(q): k=re.match(r'([A-G])([#b]*)(\d)',q); return SEMI[k[1]]+k[2].count('#')-k[2].count('b')+12*(int(k[3])+1)
def written(P,m,q):
    d=dia_of(q)-transpose_dia_at(P,m); n=midi(q)-(P.transpose if transpose_dia_at(P,m)!=-7 or P.transpose==-12 else -12); let=L[d%7]; nat=SEMI[let]+12*(d//7+1); return d,let,n-nat
N=[]
for t in T:
    m=t['m']; M=pc.measures[m]; sm=staff_map(sc,t['page'],t['sys']); p=t['page']; G=defaultdict(lambda: defaultdict(list)); xs=defaultdict(list); X={}
    for (part,v),evs in M.voices.items():
        P=sc.parts.get(part); st0=(sm or {}).get(part,P.staff)
        for e in evs:
            if e.rest or e.grace: continue
            st=e.staff_override if e.staff_override is not None else st0
            if st is None: continue
            for q in e.pitches: G[st][e.onset].append((part,str(q),e.dur,*written(P,m,str(q))))
    for st,g in G.items():
        f=[o for o in sorted(g) if any(z[2]<2 for z in g[o])]; b=verify.group_detected([i for i in det[m].get(st,[]) if i['kind']=='filled'],False)
        if len(b)==len(f):
            for o,(x,_,_) in zip(f,b): X[st,o]=x; xs[o].append(x)
    for st,g in G.items():
        k=t['staves'][st]; comps(p); s=ST[p][k]
        for o in sorted(g):
            x=X.get((st,o)) or (float(np.median(xs[o])) if o in xs else None)
            for part,q,du,d,let,al in g[o]:
                a=None; yy=None
                if x is not None:
                    pos=CLEF_TOP[clef_at(sc,p,t['sys'],st,x,O)]-d; yy=ypos(s,x,pos); a=acc(p,x,yy,len(g[o])>1)
                N.append(dict(m=m,p=p,part=part,st=st,on=float(o),q=q,d=d,let=let,al=al,acc=a,x=x,y=yy))
# key signature per page, part, letter: most common alteration of notes without accidental that open their line in the bar
first=set(); K=defaultdict(Counter)
for n in N:
    k=(n['m'],n['st'],n['d'])
    if k not in first and n['acc'] is False: K[n['p'],n['part'],n['let']][n['al']]+=1; K[(n['p']//1),'*'+('Cl' if n['part'][:2]=='Cl' else 'brass' if n['part'][:2] in('Hn','Tp') else 'C'),n['let']][n['al']]+=1
    first.add(k)
state={}; A=[];B=[];C=[]
for n in N:
    fam='*'+('Cl' if n['part'][:2]=='Cl' else 'brass' if n['part'][:2] in('Hn','Tp') else 'C'); c=K[n['p'],fam,n['let']]; key=c.most_common(1)[0][0] if c else 0
    if fam=='*brass': key=0
    k=(n['m'],n['st'],n['d']); prev=state.get(k); exp=prev if prev is not None else key; state[k]=n['al']
    n['exp']=exp
    if n['acc'] is None: continue
    if n['al']!=exp and not n['acc']: (A if prev is not None else B).append(n)
    if n['al']==exp and n['acc'] and prev is None: C.append(n)

import json
TP=defaultdict(list); W,H=11,29
def cut(n,dx,dy=0):
    x=int(n['x'])-dx; y=int(n['y'])+dy; a=IM[n['p']][y-H:y+H+1,x-W:x+W+1]; return a.astype(np.float32) if a.shape==(2*H+1,2*W+1) else None
kind=lambda al:{0:'n',1:'#',-1:'b'}.get(al)
# learn: changes confirmed by a printed sign on single notes; align by the strongest column of the sign (30 px left of the head)
R=[n for n in N if n.get('exp') is not None and n['al']!=n['exp'] and n['acc'] and kind(n['al'])]
seed={}
for k in 'n#b':
    P=[cut(n,31) for n in R if kind(n['al'])==k]; P=[a for a in P if a is not None]; m=np.mean(P,0)
    for it in range(4):
        Q=[]
        for n in [n for n in R if kind(n['al'])==k][:500]:
            x=int(n['x']);y=int(n['y']); a=IM[n['p']][y-H-5:y+H+6,x-46-W:x-22+W].astype(np.float32)
            if a.shape!=(2*H+11,24+2*W): continue
            r=cv2.matchTemplate(a,m.astype(np.float32),cv2.TM_CCOEFF_NORMED); _,v,_,(px,py)=cv2.minMaxLoc(r)
            if v>.45 or it==0: Q.append(a[py:py+2*H+1,px:px+2*W+1])
        m=np.mean(Q,0)
    seed[k]=m.astype(np.float32); print(k,len(P),len(Q))
D=[]; ok=Counter()
for n in N:
    if n['acc'] is None or 'exp' not in n: continue
    x=int(n['x']);y=int(n['y']); a=IM[n['p']][y-H-5:y+H+6,x-52-W:x-20+W].astype(np.float32)
    if a.shape!=(2*H+11,32+2*W): continue
    v={k:float(cv2.matchTemplate(a,t,cv2.TM_CCOEFF_NORMED).max()) for k,t in seed.items()}; b=max(v,key=v.get)
    if v[b]<.62: ok['none']+=1; continue
    want=kind(n['al'])
    if want==b: ok['agree']+=1
    elif want and v[b]-v[want]>.1: n['see']=b; n['v']=round(v[b],2); D.append(n)
    else: ok['unclear']+=1
print('signs that agree with the transcription:',ok['agree'],' other sign printed:',len(D))
for t,Z in (('changes inside the bar, no sign found',A),('altered against the key, no sign found',B),('another sign is printed',D)):
    print('==',t,len(Z)); [print(n['p'],f"m{n['m']}",n['part'],round(n['on']+1,2),n['q'],n.get('see','')) for n in Z]
for n in A+B: n.setdefault('see','-'); n.setdefault('v','')
def sheet(L,name,cols=14):
    tw,th=128,128; rows=-(-len(L)//cols); o=np.full((rows*th,cols*tw),255,np.uint8)
    for i,n in enumerate(L):
        r,c=divmod(i,cols); im=IM[n['p']]; x,y=int(n['x']),int(n['y']); a=(255-255*im[y-50:y+50,x-84:x+36]).astype(np.uint8); yy,xx=r*th,c*tw
        o[yy+26:yy+126,xx+3:xx+123][:a.shape[0],:a.shape[1]]=a; w=n['let']+{0:'n',1:'#',-1:'b',2:'x',-2:'bb'}[n['al']]
        cv2.putText(o,f"{n['m']} {n['part']}",(xx+3,yy+11),0,.38,0,1); cv2.putText(o,f"{n['on']+1:.1f} {w} see {n['see']} {n['v']}",(xx+3,yy+23),0,.33,0,1)
    cv2.imwrite(name,o)
S=sys.argv[2]; [sheet(D[i:i+98],S+'/accidental_other_%d.png'%(i//98)) for i in range(0,min(len(D),392),98)]; [sheet((A+B)[i:i+98],S+'/accidental_missing_%d.png'%(i//98)) for i in range(0,len(A+B),98)]
