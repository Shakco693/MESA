import sys,re
p=sys.argv[1]
a=int(sys.argv[2]); b=int(sys.argv[3])
s=open(p,encoding='utf8',errors='replace').read().splitlines()
for i in range(a,min(b,len(s))+1):
 l=s[i-1]
 if '//' in l:
  # preserve strings roughly
  q=False
  for j in range(len(l)-1):
   if l[j]=='"' and (j==0 or l[j-1]!='\\'): q=not q
   if not q and l[j:j+2]=='//':
    l=l[:j]; break
 l=l.strip()
 if l and l not in ['{','}']:
  try:
   if 'Ã' in l or 'â' in l: l=l.encode('cp1252').decode('utf8')
  except: pass
  print(f'{i}:{l}')
