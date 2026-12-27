import sys,struct,os,hashlib,gzip,lzma,zlib
d=open(sys.argv[1],'rb').read(); out=sys.argv[2]; os.makedirs(out,exist_ok=True)
(mg,tot,ds,dstr,rsv,ver,lc,bc,ss,sz)=struct.unpack('>10I',d[:40])
p=ds; path=[]; nodes={}
def s(o):
    e=d.index(b'\0',dstr+o); return d[dstr+o:e].decode()
while True:
    t=struct.unpack('>I',d[p:p+4])[0]; p+=4
    if t==1:
        e=d.index(b'\0',p); n=d[p:e].decode(); p=(e+4)&~3; path.append(n); nodes['/'.join(path)]={}
    elif t==2: path.pop()
    elif t==3:
        l,no=struct.unpack('>II',d[p:p+8]); p+=8; nodes['/'.join(path)][s(no)]=d[p:p+l]; p=(p+l+3)&~3
    elif t==9: break
for n,pr in nodes.items():
    txt={k:(v.rstrip(b'\0').decode('latin1') if k not in('data','value','load','entry') and len(v)<200 else (v.hex() if len(v)<=32 else f'<{len(v)}>')) for k,v in pr.items()}
    print(n,txt)
    if 'data' in pr:
        b=pr['data']; c=pr.get('compression',b'').rstrip(b'\0')
        open(os.path.join(out,n.strip('/').replace('/','_')+'.'+(c.decode() or 'raw')),'wb').write(b)
