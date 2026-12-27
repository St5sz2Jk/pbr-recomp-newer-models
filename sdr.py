"""Reads Battle Revolution's model files (.sdr, big-endian; layout: gs/GSsceneData.hpp)."""
import struct
class R:
    def __init__(s,d): s.d=d
    def u(s,f,o): v=struct.unpack_from('>'+f,s.d,o); return v[0] if len(v)==1 else v
    def name(s,o): return s.d[o:s.d.index(b'\0',o)].decode('latin1') if o else None
def track(r,o,c):
    v,k,n,dur,kf,kn=r.u('IIH2xfIH',o); keys=[r.u('4Hf',kf+12*i) for i in range(kn)]
    w=4 if c['ch']==1 and not c['comp'] and c['type']==2 else 3 if c['ch'] in(0,1,2,10,11,12) and not c['comp'] else 1
    f,sz=({5:('B',1),6:('b',1),7:('H',2),8:('h',2)}.get(c['type'],('f',4)))
    if c['ch'] in (17,19,23,24,25,27,28) and not c['comp']: f,sz,w='B',1,4
    elif c['ch'] in (18,20,22) and not c['comp']: w=2
    elif f!='f': w=1
    vals=[r.u(f*w,v+sz*w*i) for i in range(n)]
    return dict(count=n,dur=dur,keys=keys,vals=vals,ctl=k)
def keyframes(r,o):
    out=[]
    while o:
        a,n,c,l,nx=r.u('HHIfI',o); chs=[]
        for i in range(n):
            q=c+16*i; z=r.u('4BHBBII',q); ch=dict(on=z[0],ch=z[1],comp=z[2],b3=z[3],index=z[4],type=z[5],exp=z[6],cb=z[8]); ch['track']=track(r,z[7],ch) if z[7] else None; chs.append(ch)
        out.append(dict(anim=a,len=l,ch=chs)); o=nx
    return out
def boxd(r,o):
    if not o: return None
    b=dict(min=r.u('3f',o),max=r.u('3f',o+12),keys=[])
    n,p=r.u('H2xI',o+24)
    for i in range(n): c,a,f,k=r.u('HBBI',p+8*i); b['keys'].append((c,a,f,[r.u('6f' if f&15==0 else '6h',k+(24 if f&15==0 else 12)*j) for j in range(c)]))
    return b
def weights(r,o):
    a,ap,b,bp,bw,c,cp=r.u('H2xIH2xIIH2xI',o)
    s=[r.u('HH',ap+4*i) for i in range(a)]; p=[r.u('3H',bp+6*i) for i in range(b)]; n=sum(x[0] for x in p)
    return dict(singles=s,pairs=p,pw=[r.u('H',bw+2*i) for i in range(n)],verts=[r.u('5H',cp+10*i) for i in range(c)])
def mesh(r,o):
    out=[]
    while o:
        z=r.u('IIIH2xIIIII',o); at=[r.u('8B',z[4]+8*i) for i in range(23)] if z[4] else []
        out.append(dict(f0=z[0],rs=z[1],mat=z[2],c=z[3],attrs=[a for a in at if a[0]!=255 and any(a[1:])] or at,raw=at,dl=r.d[z[5]:z[5]+z[6]],_20=z[8])); o=z[7]
    return out
def model(r,o):
    f,n,a4,uvn,v,w,vc,uv,me,bx,ex=r.u('4H7I',o); st=12 if f&32 else 6
    m=dict(flags=f,n=n,_4=a4,stride=st*4,verts=[r.u('%df'%st,v+4*st*i) for i in range(n)] if v else [],weights=weights(r,w) if w else None,colors=vc)
    m['uv']=[]
    for i in range(uvn): p,c=r.u('IH',uv+8*i); m['uv'].append([r.u('2f',p+8*j) for j in range(c)])
    m['meshes']=mesh(r,me); m['box']=boxd(r,bx); m['extra']=(r.u('3f',r.u('I',ex)) if r.u('I',ex) else None,)+r.u('fI',ex+4) if ex else None; return m
def node(r,o,depth=0,parent=None,out=None):
    out=[] if out is None else out
    while o:
        t,nm,ix,fl,T,Q,S,P,f1c,an,ch,nx,_2c=r.u('IIHHIIIIfIIII',o); V=lambda p:r.u('3f',p) if p else None
        n=dict(off=o,type=t,name=r.name(nm),index=ix,flags=fl,t=V(T),r=V(Q),s=V(S),piv=r.u('9f',P) if P else None,_1c=f1c,anim=keyframes(r,an),parent=parent,depth=depth,_2c=_2c)
        if t==2: n['joint']=r.u('I3fI12fI',o+48)
        if t==3: a,b,c=r.u('3I',o+48); n['model']=model(r,a) if a else None; n['mtx']=r.u('12f',b) if b else None; n['_38']=c
        out.append(n); node(r,ch,depth+1,ix,out); o=nx
    return out
def texture(r,o):
    z=r.u('HHBBBB7I',o); m=r.u('9I',o+0x28); return dict(off=o,w=z[0],h=z[1],bpp=z[2],mips=z[3],_6=z[4],flags=z[5],fmt=z[6],pal=z[7],wraps=z[8],wrapt=z[9],minf=z[10],magf=z[11],ff=z[12],ptr=m,size=r.u('I',o+0x4c),head=r.d[o:o+0x80].hex())
def material(r,o):
    d=dict(off=o,name=r.name(r.u('I',o)),col=r.d[o+4:o+12].hex(),c=r.d[o+12:o+24].hex(),tex=r.u('5I',o+0x18),uv=[],x40=r.u('4I',o+0x40),x50=r.u('I',o+0x50),b54=r.d[o+0x54:o+0x68].hex(' ',4),f68=r.u('f',o+0x68),b6c=r.d[o+0x6c:o+0x7c].hex(' ',4),f7c=r.u('f',o+0x7c),b80=r.d[o+0x80:o+0x84].hex(),anim=keyframes(r,r.u('I',o+0x84)))
    for p in r.u('5I',o+0x2c): d['uv'].append((r.d[p:p+4].hex(),)+r.u('5f',p+4) if p else None)
    d['x40d']=[r.d[p:p+8].hex() for p in d['x40'] if p]; return d
def load(d):
    r=R(d); z=r.u('2I4I4HIII',0); s=dict(version=d[:8].hex(),f20=z[10],env=z[11],_28=z[12])
    L=lambda p,n:[r.u('I',p+4*i) for i in range(n)]
    s['tex']=[texture(r,o) for o in L(z[3],z[7])]; s['rs']=[(o,r.d[o:o+28].hex(' ',4)) for o in L(z[4],z[8])]; s['mat']=[material(r,o) for o in L(z[5],z[9])]; s['obj']=[]
    for o in L(z[2],z[6]):
        nm,i,nc,ac,a,al,root,bb,ex=r.u('I4H4I',o); O=dict(name=r.name(nm),id=i,nodes_n=nc,_a=a,anims=[],nodes=node(r,root),bb=r.u('18f',bb) if bb else None,ex=r.u('IfI',ex) if ex else None)
        for k in range(ac):
            q=al+48*k; w=r.u('I3fIIHHIIHH4BI',q); O['anims'].append(dict(name=r.name(w[0]),_4=w[1],_8=w[2],len=w[3],l10=[r.u('H',w[4]+2*j) for j in range(w[6])] if w[4] else None,l14=[r.u('H',w[5]+2*j) for j in range(w[7])] if w[5] else None,e1=[r.u('fH',w[8]+8*j) for j in range(w[10])] if w[8] else None,e2=[r.u('fH',w[9]+8*j) for j in range(w[11])] if w[9] else None,b=w[12:16],_2c=w[16]))
        s['obj'].append(O)
    return s
