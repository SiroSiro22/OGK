import hashlib
import json
import subprocess
import zipfile
import pytest
from server.app.lab_package import build,verify,REQUIRED,MANIFEST


def repo(tmp_path):
    root=tmp_path/'source';root.mkdir()
    for name in REQUIRED:
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('committed lab fixture',encoding='utf-8')
    for args in (['init','-q'],['config','user.email','lab-test@example.com'],['config','user.name','Lab Test'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git',*args],cwd=root,check=True,capture_output=True)
    return root


def test_package_uses_committed_source_excludes_data_and_detects_tamper(tmp_path):
    root=repo(tmp_path)
    (root/'README.md').write_text('uncommitted edit',encoding='utf-8')
    (root/'.local').mkdir();(root/'.local'/'server.key.dpapi').write_text('private key fixture')
    (root/'server'/'ogk.db').write_text('private database fixture')
    output=tmp_path/'lab.zip';result=build(output,root)
    assert result['sha256']==hashlib.sha256(output.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):build(output,root)
    target=tmp_path/'lab';target.mkdir()
    with zipfile.ZipFile(output) as archive:
        assert 'server/ogk.db' not in archive.namelist()
        assert not any('.local' in name or name.endswith('.dpapi') for name in archive.namelist())
        assert archive.read('README.md')==b'committed lab fixture'
        archive.extractall(target)
    assert verify(target)['verified'] is True
    (target/'README.md').write_text('modified',encoding='utf-8')
    assert verify(target)['mismatches']==['README.md']


def test_committed_database_refused_and_manifest_traversal_refused(tmp_path):
    root=repo(tmp_path)
    (root/'server'/'leak.db').write_text('private fixture')
    subprocess.run(['git','add','server/leak.db'],cwd=root,check=True,capture_output=True)
    subprocess.run(['git','commit','-qm','unsafe fixture'],cwd=root,check=True,capture_output=True)
    with pytest.raises(ValueError,match='Unsafe'):build(tmp_path/'unsafe.zip',root)
    assert not (tmp_path/'unsafe.zip').exists()
    manifest={'format':'ogk-lab-package-v1','commit':'a'*40,'files':{**{name:'0'*64 for name in REQUIRED},'../outside':'0'*64}}
    (root/MANIFEST).write_text(json.dumps(manifest),encoding='utf-8')
    with pytest.raises(ValueError,match='Unsafe'):verify(root)


def test_portable_acceptance_retains_build_commit_and_detects_modified_source(tmp_path,monkeypatch):
    from server.app.acceptance import prepare
    root=repo(tmp_path)
    (root/'report'/'test-plan.md').write_text('| F1-01 | Measure active time | Error within 30 seconds/hour | Not measured |',encoding='utf-8')
    files={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in REQUIRED}
    (root/MANIFEST).write_text(json.dumps({'format':'ogk-lab-package-v1','commit':'a'*40,'files':files}),encoding='utf-8')
    def no_git(*args,**kwargs):raise FileNotFoundError('Git not installed on lab machine')
    monkeypatch.setattr(subprocess,'check_output',no_git)
    result=prepare(root)
    assert result['commit']=='a'*40 and result['package_integrity']['verified'] is True
    assert not result['worktree_dirty'] and result['overall_status']=='NOT_ACCEPTED'
    (root/'README.md').write_text('modified',encoding='utf-8')
    result=prepare(root)
    assert result['worktree_dirty'] and not result['package_integrity']['verified']
