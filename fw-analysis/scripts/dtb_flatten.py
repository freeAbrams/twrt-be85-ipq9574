# flatten dtb -> "path prop = value" lines, resolving phandles to paths heuristically (only for exact cell matches in known props)
import sys,struct,re
d=open(sys.argv[1],'rb').read()
(mg,tot,ds,dstr)=struct.unpack('>4I',d[:16])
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
ph={}
for n,pr in nodes.items():
    for k in('phandle','linux,phandle'):
        if k in pr: ph[struct.unpack('>I',pr[k])[0]]=n
refp=re.compile(r'(gpios?$|gpio$|-supply|pinctrl-\d|clocks|resets|phys$|phy-handle|interrupt-parent|iommus|memory-region|mdio|-parent|handle|cooling-device|trip|thermal-sensors|interconnects|power-domains|^qcom,.*(rproc|bus|bam)|pwms|nand)')
for n,pr in sorted(nodes.items()):
    for k,v in sorted(pr.items()):
        if k in('phandle','linux,phandle'): continue
        if len(v)==0: val='<true>'
        elif v[-1]==0 and all(32<=c<127 or c==0 for c in v) and v[0]!=0: val=repr(v.rstrip(b'\0').decode())
        elif len(v)%4==0:
            c=struct.unpack('>%dI'%(len(v)//4),v)
            if refp.search(k): val=' '.join('&'+ph[x].split('/')[-1] if x in ph and x>0x0 and (i==0 or x>=1) and x in ph and (i==0 or 'pinctrl' in k) else hex(x) for i,x in enumerate(c))
            else: val=' '.join(hex(x) for x in c)
        else: val=v.hex()
        print(f'{n or "/"} {k} = {val}')
    if not pr: print(f'{n} (empty)')
