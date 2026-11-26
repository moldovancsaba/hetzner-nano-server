"""Release delivery queue fixes while preserving installed exchange hooks."""
import argparse,base64,difflib,hashlib,json,pathlib,shlex,subprocess,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'integration'/'ops'))
import deploy_factory
ROOT=pathlib.Path(__file__).resolve().parents[1]/'factory'
MODULES=['pipeline.py','growth.py','portfolio.py','program_updates.py','worker.py']
REMOTE=deploy_factory.REMOTE[:deploy_factory.REMOTE.index('configpath=root/')]+r'''
configpath=root/'factory.json';config=configpath.read_bytes();files={}
for name,changes in payload['changes'].items():
 path=root/name;raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=payload['expected'][name]:raise RuntimeError('Native source changed')
 source=raw.decode()
 for before,after in changes:
  if source.count(before)==1:source=source.replace(before,after,1)
  elif source.count(after)!=1:raise RuntimeError('Native patch boundary changed: '+name)
 compile(source,name,'exec');files[name]=source.encode()
path=root/'delivery_progress.py'
if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()!=payload['expected'].get('delivery_progress.py'):raise RuntimeError('Progress module changed')
files['delivery_progress.py']=base64.b64decode(payload['module']);compile(files['delivery_progress.py'],'delivery_progress.py','exec')
if not stop_idle():print(json.dumps({'state':'busy','applied':False}));sys.exit(0)
backup=pathlib.Path('/var/backups/source-exchange')/('delivery-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
backup.mkdir(parents=True,mode=0o700);previous={n:(root/n).exists() for n in files}
try:
 if configpath.read_bytes()!=config:raise RuntimeError('Factory configuration changed')
 for n in files:
  if previous[n]:shutil.copy2(root/n,backup/n)
 with database() as db,sqlite3.connect(backup/'factory.sqlite3') as saved:db.backup(saved)
 os.chmod(backup/'factory.sqlite3',0o600)
 for n,raw in files.items():
  tmp=root/(n+'.delivery-release');tmp.write_bytes(raw);os.chmod(tmp,0o644);tmp.replace(root/n)
 sys.path.insert(0,str(root));import delivery_progress
 delivery_progress.initialize(database)
 command('systemctl','start',unit)
 health={}
 for _ in range(30):
  try:
   with urllib.request.urlopen('http://127.0.0.1:9089/health',timeout=1) as response:health=json.load(response)
   if health.get('status')=='ok':break
  except OSError:time.sleep(.2)
 if health.get('status')!='ok':raise RuntimeError('Health check failed')
 if configpath.read_bytes()!=config:raise RuntimeError('Configuration changed')
 print(json.dumps({'applied':True,'state':'healthy','config_unchanged':True,'backup':str(backup),'files':{n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()}}))
except BaseException:
 active=command('systemctl','show',unit,'--property=MainPID','--value')!='0'
 if active and not stop_idle():raise RuntimeError('Recovery requires idle factory; backup retained')
 for n in files:
  if previous[n] and (backup/n).exists():shutil.copy2(backup/n,root/n)
  elif not previous[n] and (root/n).exists():(root/n).unlink()
 command('systemctl','start',unit);raise
'''


def changes(name,base):
    old=subprocess.check_output(['git','show',base+':paperclip/factory/'+name],cwd=ROOT).decode().splitlines(keepends=True)
    new=(ROOT/name).read_text().splitlines(keepends=True)
    groups=difflib.SequenceMatcher(a=old,b=new).get_grouped_opcodes(2)
    return [(''.join(old[g[0][1]:g[-1][2]]),''.join(new[g[0][3]:g[-1][4]])) for g in groups]


def run(host,key,base):
    command=['ssh','-i',key,'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8',host]
    names=MODULES+['delivery_progress.py']
    preflight="python3 -c "+shlex.quote("import pathlib,hashlib,json; r=pathlib.Path('/opt/narimato-factory'); print(json.dumps({n:hashlib.sha256((r/n).read_bytes()).hexdigest() for n in "+repr(names)+" if (r/n).exists()}))")
    expected=json.loads(subprocess.check_output(command+[preflight],timeout=20))
    payload={'expected':expected,'changes':{n:changes(n,base) for n in MODULES},'module':base64.b64encode((ROOT/'delivery_progress.py').read_bytes()).decode()}
    result=subprocess.run(command+['python3 -c '+shlex.quote(REMOTE)],input=json.dumps(payload),capture_output=True,text=True,timeout=70)
    if result.returncode:
        print(result.stderr[-1800:],file=sys.stderr);raise ValueError('Delivery release failed; inspect retained backup and native service')
    return json.loads(result.stdout)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--host',required=True);parser.add_argument('--ssh-key',required=True);parser.add_argument('--base',required=True);args=parser.parse_args()
    print(json.dumps(run(args.host,args.ssh_key,args.base)))
