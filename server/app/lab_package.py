"""Export committed source for an isolated Windows lab, excluding local data and keys."""
import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path,PurePosixPath

ROOT=Path(__file__).resolve().parents[2]
SOURCES=('Agent','server','shared','scripts','report','tests','README.md','PRIVACY.md','requirements.txt','pip.ini','.gitignore')
REQUIRED={'Agent/ogk_agent/main.py','server/app/main.py','scripts/setup.ps1','requirements.txt','README.md','PRIVACY.md','report/test-plan.md','shared/domain_categories.csv'}
MANIFEST='LAB_BUILD.json'


def safe_name(name):
    path=PurePosixPath(name)
    forbidden={'.local','.venv','.git','__pycache__','.env','cache'}
    if not name or '\\' in name or ':' in name or path.is_absolute() or '..' in path.parts or any(part in forbidden for part in path.parts):return False
    if name.lower().endswith(('.db','.db-wal','.db-shm','.sqlite3','.key','.key.dpapi','.pem','.pfx','.p12','.pyc')):return False
    return path.parts[0] in SOURCES


def build(destination,root=ROOT):
    root=Path(root);destination=Path(destination)
    if destination.suffix.lower()!='.zip':raise ValueError('Lab package destination must end with .zip')
    if destination.exists() or destination.with_suffix('.zip.sha256').exists():raise FileExistsError('Package or checksum already exists')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if not re.fullmatch('[a-f0-9]{40,64}',commit):raise ValueError('Invalid Git commit')
    tree=subprocess.check_output(['git','ls-tree','-rz',commit,'--',*SOURCES],cwd=root)
    files={}
    for record in tree.split(b'\0'):
        if not record:continue
        metadata,raw_name=record.split(b'\t',1);mode,kind,_=metadata.split()
        name=raw_name.decode('utf-8')
        if kind!=b'blob' or mode not in (b'100644',b'100755') or not safe_name(name):raise ValueError('Unsafe or non-source entry in lab package')
        files[name]=subprocess.check_output(['git','show',f'{commit}:{name}'],cwd=root)
    if not REQUIRED.issubset(files):raise ValueError('Committed source is missing required lab files')
    manifest={'format':'ogk-lab-package-v1','commit':commit,'files':{name:hashlib.sha256(data).hexdigest() for name,data in sorted(files.items())},'note':'Committed source only. No existing database, cache, keys, credentials or Python runtime are included.'}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,data in sorted(files.items()):archive.writestr(name,data)
        archive.writestr(MANIFEST,json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8'))
    digest=hashlib.sha256(destination.read_bytes()).hexdigest()
    with destination.with_suffix('.zip.sha256').open('x',encoding='ascii') as stream:stream.write(f'{digest}  {destination.name}\n')
    return {'path':str(destination.resolve()),'sha256':digest,'commit':commit,'source_files':len(files)}


def verify(root=ROOT):
    root=Path(root).resolve()
    manifest=json.loads((root/MANIFEST).read_text(encoding='utf-8'))
    if manifest.get('format')!='ogk-lab-package-v1' or not re.fullmatch('[a-f0-9]{40,64}',manifest.get('commit','')):raise ValueError('Invalid lab build manifest')
    files=manifest.get('files')
    if not isinstance(files,dict) or not REQUIRED.issubset(files):raise ValueError('Manifest lacks required source files')
    failures=[]
    for name,digest in files.items():
        if not safe_name(name) or not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('Unsafe manifest entry')
        path=(root/name).resolve()
        if not path.is_relative_to(root):raise ValueError('Manifest path escapes lab root')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:failures.append(name)
    return {'commit':manifest['commit'],'verified':not failures,'source_files':len(files),'mismatches':failures,'note':'Checks listed source files against the package manifest; does not verify publisher identity or unlisted runtime files.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    create=commands.add_parser('build');create.add_argument('--output',type=Path,required=True)
    commands.add_parser('verify')
    args=parser.parse_args()
    result=build(args.output) if args.command=='build' else verify()
    print(json.dumps(result,indent=2))
    if result.get('verified') is False:raise SystemExit(1)


if __name__=='__main__':main()
