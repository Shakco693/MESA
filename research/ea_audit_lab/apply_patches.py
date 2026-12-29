import os,sys,json,shutil

def apply(root,patchfile,backup=None,dry=False):
 patches=json.load(open(patchfile,encoding='utf-8'))
 pending={}
 for f,ops in patches.items():
  p=os.path.join(root,*f.split('/'))
  b=open(p,'rb').read()
  s=b.decode('utf-8')
  nl='\r\n' if '\r\n' in s else '\n'
  for k,(old,new,count) in enumerate(ops):
   o=old.replace('\n',nl); n=new.replace('\n',nl)
   got=s.count(o)
   if got!=count:
    raise SystemExit(f'{f}: patch {k} expected {count} matches, got {got}: {old[:180]!r}')
   s=s.replace(o,n)
  pending[p]=s.encode('utf-8')
 if dry:
  print('dry run OK',len(pending));return
 for p,b in pending.items():
  if backup:
   suffix=backup[p] if isinstance(backup,dict) else backup
   bp=p+'.bak_'+suffix
   if os.path.exists(bp):
    raise SystemExit('Backup already exists: '+bp)
 for p,b in pending.items():
  if backup:
   suffix=backup[p] if isinstance(backup,dict) else backup
   shutil.copy2(p,p+'.bak_'+suffix)
  with open(p,'wb') as out:out.write(b)
  print('patched',p)

if __name__=='__main__':
 root,pf=sys.argv[1],sys.argv[2]
 mode=sys.argv[3] if len(sys.argv)>3 else 'dry'
 if mode=='deploy':
  patches=json.load(open(pf,encoding='utf-8'))
  vers={'GOLD_NEXUS':'v425','NEXUS_BTC_V858':'v871','NEXUS_ETH':'v101','NEXUS_US100':'v100'}
  backups={os.path.join(root,*f.split('/')):vers[f.split('/')[0]] for f in patches}
  apply(root,pf,backups)
 elif mode=='local':
  apply(root,pf)
 else:
  apply(root,pf,dry=True)
