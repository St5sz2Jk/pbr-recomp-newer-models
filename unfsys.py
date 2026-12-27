import struct,sys,os
def lzss(d,n):
    r=bytearray(4096);p=4096-18;o=bytearray();i=0
    while len(o)<n and i<len(d):
        f=d[i];i+=1
        for b in range(8):
            if len(o)>=n or i>=len(d):break
            if f>>b&1:c=d[i];i+=1;o.append(c);r[p]=c;p=(p+1)&4095
            else:
                a,l=d[i],d[i+1];i+=2;q=a|(l&0xF0)<<4
                for k in range((l&15)+3):c=r[(q+k)&4095];o.append(c);r[p]=c;p=(p+1)&4095
    return bytes(o[:n])
def entries(path):
    D=open(path,'rb').read();U=lambda o:struct.unpack_from('>I',D,o)[0]
    n=U(0xC);t=U(U(0x18))
    for k in range(n):
        e=U(t+4*k);fid,off,size,fl,_,csize=struct.unpack_from('>6I',D,e)
        x=D[off:off+csize]
        if x[:4]==b'LZSS':x=lzss(x[16:],struct.unpack_from('>I',x,4)[0])
        no=U(e+0x24);nm=D[no:D.index(b'\0',no)].decode('latin1') if no else ''
        yield fid,nm,x
if __name__=='__main__':
    os.makedirs(sys.argv[2],exist_ok=True)
    for f,n,x in entries(sys.argv[1]):
        open(f'{sys.argv[2]}/{f:08X}','wb').write(x);print(f'{f:08X} {n:20} {len(x):8} {x[:16].hex()}')
