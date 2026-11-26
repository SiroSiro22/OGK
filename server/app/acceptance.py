"""Prepare evidence records without exercising Windows enforcement or altering data."""
import argparse
import importlib.metadata
import json
import platform
import re
import subprocess
from datetime import datetime,timezone
from pathlib import Path
from .safety import permanent_domains,safety_profile

ROOT=Path(__file__).resolve().parents[2]


def prepare(root=ROOT):
    root=Path(root)
    cases=[]
    for line in (root/'report'/'test-plan.md').read_text(encoding='utf-8-sig').splitlines():
        columns=[value.strip() for value in line.strip().strip('|').split('|')]
        if len(columns)==4 and re.fullmatch(r'(?:F[1-5]|UI|SVC)-\d{2}',columns[0]):
            cases.append({'id':columns[0],'steps':columns[1],'acceptance':columns[2],'status':'NOT_RUN','observed':None,'evidence':[],'tester':None})
    if not cases:raise ValueError('No acceptance cases found in report/test-plan.md')
    try:
        top=subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=root,encoding='utf-8',stderr=subprocess.DEVNULL).strip()
        if Path(top).resolve()!=root.resolve():raise ValueError('Not the project Git root')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
        dirty=bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=normal'],cwd=root,text=True,stderr=subprocess.DEVNULL).strip())
    except (OSError,ValueError,subprocess.CalledProcessError):commit='unknown';dirty=None
    package=None
    if (root/'LAB_BUILD.json').is_file():
        from .lab_package import verify
        package=verify(root)
        if commit=='unknown':commit=package['commit'];dirty=not package['verified']
    versions={}
    for name in ('fastapi','sqlalchemy','uvicorn','pywin32','psutil','dnslib'):
        try:versions[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:versions[name]='not-installed'
    return {'schema_version':1,'prepared_at':datetime.now(timezone.utc).isoformat(),'commit':commit,'worktree_dirty':dirty,'package_integrity':package,'python':platform.python_version(),'system':platform.system(),'system_release':platform.release(),'packages':versions,'safety':{**safety_profile(),'permanent_domains':permanent_domains()},'execution_performed':False,'overall_status':'NOT_ACCEPTED','note':'Preparation and preflight are not measured Windows acceptance. Fill actual observations and evidence after each authorized lab run. Never include credentials or child data.','cases':cases}


def main():
    parser=argparse.ArgumentParser(description='Prepare a lab acceptance record; does not lock, terminate, change DNS or start a service')
    parser.add_argument('--directory',type=Path,required=True)
    args=parser.parse_args()
    result=prepare()
    args.directory.mkdir(parents=True,exist_ok=True)
    path=args.directory/'acceptance.json'
    with path.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(f'Prepared {len(result["cases"])} NOT_RUN cases: {path}')
    print('No Windows enforcement or acceptance measurements were performed.')


if __name__=='__main__':main()
