"""Atomic, operator-only replacement of a pending enrollment code; no cache/key access."""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path


def replace_pair_code(path,code):
    path=Path(path)
    code=code.strip().upper()
    if not re.fullmatch('[A-Z2-9]{8}',code):raise ValueError('Invalid pairing code format')
    if path.is_symlink():raise ValueError('Configuration must not be a symbolic link')
    with path.open('rb') as stream:raw=stream.read(65537)
    if len(raw)>65536:raise ValueError('Configuration exceeds size limit')
    settings=json.loads(raw.decode('utf-8-sig'))
    if not isinstance(settings,dict) or not {'server_url','child_windows_user','ipc_token','port'}.issubset(settings):raise ValueError('Invalid service configuration')
    settings['pair_code']=code
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix='.ogk-service-',suffix='.tmp',delete=False) as stream:
            temporary=Path(stream.name)
            json.dump(settings,stream,ensure_ascii=False,indent=2);stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path);temporary=None
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    args=parser.parse_args()
    try:replace_pair_code(args.config,sys.stdin.readline())
    except (OSError,ValueError,TypeError):
        print('Could not update pairing configuration. Existing cache and DPAPI keys were not accessed.',file=sys.stderr);raise SystemExit(1)
    print('Pending pairing code replaced. IPC settings, cache and DPAPI keys were preserved.')


if __name__=='__main__':main()
