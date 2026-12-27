import re,sys
t=open(sys.argv[1]).read(); t=re.sub(r'(?s)<!--.*?-->','',t)
print({k:v for k,v in re.findall(r'<(page_size|pages_per_block|total_block|density)[^>]*>(.*?)<',t)})
off=0
for p in re.findall(r'(?s)<partition>(.*?)</partition>',t):
    g=lambda k:(re.search(rf'<{k}[^>]*>(.*?)</{k}>',p,re.S) or [None,'0'])[1].strip()
    s=(int(g('size_kb'))+int(g('pad_kb')))*1024
    print(f"{g('name'):18s} off 0x{off:08x} size 0x{s:08x} ({s/1048576:.2f} MiB)"); off+=s
print('end',hex(off),off/1048576)
