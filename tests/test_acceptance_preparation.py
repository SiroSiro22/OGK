import json
import pytest
from server.app.safety import safety_profile,permanent_domains
from server.app.acceptance import prepare
from ogk_agent.dns_proxy import decide_domain


def test_safety_manifest_cannot_be_overridden_by_parent_policy(tmp_path,monkeypatch):
    path=tmp_path/'safety.json'
    path.write_text(json.dumps({'schools':['portal.school.example'],'emergency_services':['rescue.example']}),encoding='utf-8')
    monkeypatch.setenv('OGK_SAFETY_MANIFEST',str(path))
    assert safety_profile()['real_domains_configured'] is False
    domains=permanent_domains()
    for name in ('portal.school.example','sub.rescue.example','tongdai111.vn'):
        assert decide_domain(name,{'permanent_safe_domains':domains,'safe_domains':[],'blocked_domains':['school.example','rescue.example','tongdai111.vn']},{})[0]=='allow'


@pytest.mark.parametrize('value',[{'schools':['https://school.example/path']},{'schools':'school.example'},{'unknown':[]},{'emergency_services':[42]}])
def test_bad_manifest_refused_before_startup(tmp_path,monkeypatch,value):
    path=tmp_path/'safety.json';path.write_text(json.dumps(value),encoding='utf-8')
    monkeypatch.setenv('OGK_SAFETY_MANIFEST',str(path))
    with pytest.raises(ValueError):permanent_domains()


def test_acceptance_preparation_never_marks_cases_passed(monkeypatch):
    monkeypatch.delenv('OGK_SAFETY_MANIFEST',raising=False)
    result=prepare()
    assert result['execution_performed'] is False and result['overall_status']=='NOT_ACCEPTED'
    ids=[case['id'] for case in result['cases']]
    assert 'F1-01' in ids and 'SVC-03' in ids and len(ids)==len(set(ids))
    assert all(case['status']=='NOT_RUN' and not case['evidence'] and case['observed'] is None for case in result['cases'])
    assert not result['safety']['real_domains_configured']


def test_documentation_domains_do_not_count_as_real_safety_configuration(tmp_path,monkeypatch):
    path=tmp_path/'safety.json'
    path.write_text(json.dumps({'schools':['school.example.com'],'emergency_services':['rescue.example.org']}),encoding='utf-8')
    monkeypatch.setenv('OGK_SAFETY_MANIFEST',str(path))
    assert safety_profile()['real_domains_configured'] is False
