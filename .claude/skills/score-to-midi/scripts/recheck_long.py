"""recheck_long.py <score.yaml>: height of every half / whole note on a scanned score, which verify does not compare there.
Learns the look of open noteheads from those the detector agrees with, then searches the page at the x of each onset.
Prints: page measure part onset length, transcribed height (score), better height (score). About one in ten lines is a false alarm: zoom."""
import sys; import numpy as np, cv2
from collections import defaultdict
from scoremidi import notation, verify; from scoremidi.common import load_score, staff_map, dia_of, dia_name, transpose_dia_at, load_json
from scoremidi.analyze import detected, measures, systems_order, CLEF_TOP, clef_at
from scoremidi.raster.heads import staff_pos
sc=load_score(sys.argv[1]); pc=notation.load(sc.transcription); T=measures(sc); O=systems_order(sc); det=detected(sc,('filled','hollow'),T,O)
ST={}; IM={}; HD={}
def page(p):
    if p not in IM: IM[p]=(cv2.imread(str(sc.page_dir(p)/'page.png'),0)<128).astype(np.float32); ST[p]=load_json(sc.page_dir(p)/'staves.json'); HD[p]=load_json(sc.page_dir(p)/'heads.json')
    return IM[p]
def ypos(s,x,pos):                      # invert staff_pos numerically
    y0,y1=None,None; a=np.mean(s['y']) if 'y' in s else None
    lo,hi=0,6799
    for _ in range(18):
        mid=(lo+hi)/2
        if staff_pos(s,x,mid)<pos: lo=mid
        else: hi=mid
    return (lo+hi)/2
W,H=17,13
def patch(p,x,y):
    x,y=int(round(x)),int(round(y)); a=page(p)[y-H:y+H+1,x-W:x+W+1]; return a if a.shape==(2*H+1,2*W+1) else None
Q=[]; TR=defaultdict(list)
for t in T:
    m=t['m']; M=pc.measures.get(m); sm=staff_map(sc,t['page'],t['sys']); D=det[m]; p=t['page']; page(p); want=[]
    for (part,v),evs in M.voices.items():
        P=sc.parts.get(part); st0=(sm or {}).get(part,P.staff)
        for e in evs:
            if e.rest or e.grace: continue
            st=e.staff_override if e.staff_override is not None else st0
            if st is not None: want.append((st,e.onset,e.dur,[dia_of(q)-transpose_dia_at(P,m) for q in e.pitches],part))
    by=defaultdict(dict); xs=defaultdict(list)
    for st,on,du,d,_ in want:
        if du<2: by[st].setdefault(on,set()).update(d)
    for st,g in by.items():
        b=verify.group_detected([i for i in D.get(st,[]) if i['kind']=='filled'],False)
        if len(b)==len(g):
            for on,(x,_,_) in zip(sorted(g),b): xs[on].append(x)
    for st,on,du,d,part in want:
        if du<2: continue
        k=t['staves'][st]; s=ST[p][k]; X=float(np.median(xs[on])) if on in xs else None
        hs=[h for h in HD[p] if h['staff']==k and h['kind']=='hollow' and t['x0']<h['x']<t['x1'] and h.get('n',1)==1]
        for q in d:
            for h in hs:
                top=CLEF_TOP[clef_at(sc,p,t['sys'],st,h['x'],O)]
                if top-round(h['pos'])==q and (X is None or abs(h['x']-X)<30):
                    a=patch(p,h['x'],ypos(s,h['x'],round(h['pos'])))
                    if a is not None: TR[(du>=4,round(h['pos'])%2)].append(a); break
        Q.append((p,m,t,st,k,on,du,d,part,X))
tp={k:np.mean(v,0) for k,v in TR.items() if len(v)>8}; print({k:len(v) for k,v in TR.items()})
from collections import Counter; C=Counter(); bad=[]
for p,m,t,st,k,on,du,d,part,X in Q:
    s=ST[p][k]
    if X is None:
        L=t['x1']-t['x0']; r=(t['x0']+ (100 if t['first'] else 25), t['x1']-25) if du<4 else (t['x0']+(100 if t['first'] else 25), t['x1']-25)
    else: r=(X-26,X+26)
    xm=(r[0]+r[1])/2; top=CLEF_TOP[clef_at(sc,p,t['sys'],st,xm,O)]; sc_={}
    for pos in range(-6,15):
        T0=tp.get((du>=4,pos%2)); best=-1
        if T0 is None: continue
        y=ypos(s,xm,pos); 
        for x0 in np.arange(r[0],r[1],160) if X is None else [r[0]]:
            x1=min(r[1],x0+160); yy=int(round(ypos(s,(x0+x1)/2,pos))); a=page(p)[yy-H-3:yy+H+4,int(x0)-W:int(x1)+W+1]
            if a.shape[0]<2*H+1 or a.shape[1]<2*W+1: continue
            best=max(best,float(cv2.matchTemplate(a,T0.astype(np.float32),cv2.TM_CCOEFF_NORMED).max()))
        sc_[top-pos]=best
    allw={q for pp,mm,tt,s2,kk,o2,du2,d2,pt,XX in Q if mm==m and s2==st and (X is None or o2==on) for q in d2}
    for q in d:
        own=sc_.get(q,-1); o={a:b for a,b in sc_.items() if a not in allw}; bq=max(o,key=o.get)
        if own>=.6 and own>=o[bq]-.05: C['ok']+=1
        elif o[bq]>.62 and o[bq]>own+.08: C['other']+=1; bad.append((p,m,part,float(on),float(du),dia_name(q),round(own,2),dia_name(bq),round(o[bq],2),'x' if X else '?'))
        else: C['weak']+=1
print(C)
for b in bad: print(*b)
