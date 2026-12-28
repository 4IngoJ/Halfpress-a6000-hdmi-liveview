"""Copies the photos from the virtual memory card to RUN-card/ and prints their sizes.
Usage: card.py RUN
"""
import struct,sys,os
n=sys.argv[1]; f=open(n+'.sd','rb')
def rd(o,l): f.seek(o); return f.read(l)
ps=struct.unpack('<I',rd(454,4))[0]*512; b=rd(ps,512)
spc=b[13]; rsv=struct.unpack_from('<H',b,14)[0]; nf=b[16]; sf,=struct.unpack_from('<I',b,36); root,=struct.unpack_from('<I',b,44)
fat=rd(ps+rsv*512,sf*512); data=ps+(rsv+nf*sf)*512; cs=spc*512
def chain(c):
    while 2<=c<0x0ffffff8: yield c; c=struct.unpack_from('<I',fat,c*4)[0]&0x0fffffff
def read(c): return b''.join(rd(data+(x-2)*cs,cs) for x in chain(c))
out=n+'-card'; os.makedirs(out,exist_ok=True)
def jpeg(d):
    i=2; r=[]
    while i<len(d)-9:
        if d[i]!=0xff: break
        m=d[i+1]; l=struct.unpack('>H',d[i+2:i+4])[0]
        if m in(0xc0,0xc2): h,w=struct.unpack('>HH',d[i+5:i+9]); return w,h
        i+=2+l
def tiff(d,o=0):
    e='<' if d[:2]==b'II' else '>'; seen=[]; res=[]; todo=[struct.unpack_from(e+'I',d,4)[0]]
    names={0x100:'W',0x101:'H',0x103:'comp',0x9102:'',0xa002:'PixelX',0xa003:'PixelY',0xc61f:'CropOrigin',0xc620:'CropSize',0x74c7:'SonyCropTopLeft',0x74c8:'SonyCropSize',0x7038:'SonyRawImageSize'}
    while todo:
        p=todo.pop(0)
        if not p or p in seen or p+2>len(d): continue
        seen.append(p); c,=struct.unpack_from(e+'H',d,p)
        for i in range(c):
            t,ty,cnt,v=struct.unpack_from(e+'HHII',d,p+2+12*i); sz={1:1,2:1,3:2,4:4,5:8,7:1,9:4,10:8}.get(ty,1)*cnt
            q=p+2+12*i+8 if sz<=4 else v
            if t in names and names[t] and ty in(3,4) and cnt<=4: res.append((names[t],struct.unpack_from(e+'%d%s'%(cnt,'H' if ty==3 else 'I'),d,q)))
            if t in(0x8769,0x14a):
                todo+=struct.unpack_from(e+'%dI'%cnt,d,q)
        nx=p+2+12*c
        if nx+4<=len(d): todo.append(struct.unpack_from(e+'I',d,nx)[0])
    return res
def walk(c,path):
    d=read(c)
    for i in range(0,len(d),32):
        e=d[i:i+32]
        if e[0]==0: break
        if e[0]in(0xe5,0x2e) or e[11]==0x0f or e[11]&8: continue
        nm=e[:8].decode('latin1').strip()+('.'+e[8:11].decode('latin1').strip() if e[8:11].strip() else '')
        cl=struct.unpack_from('<H',e,20)[0]<<16|struct.unpack_from('<H',e,26)[0]; sz,=struct.unpack_from('<I',e,28)
        if e[11]&16: walk(cl,path+'/'+nm)
        elif nm.endswith(('JPG','ARW')):
            x=read(cl)[:sz]; open(out+'/'+nm,'wb').write(x)
            print(path+'/'+nm,sz, jpeg(x) if nm.endswith('JPG') else '', tiff(x) if nm.endswith('ARW') else tiff(x[x.find(b'Exif\0\0')+6:]))
walk(root,'')
