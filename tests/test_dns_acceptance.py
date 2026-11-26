import socket
import pytest
from dnslib import DNSRecord,RR,A,QTYPE
from dnslib.server import BaseResolver,DNSServer,DNSLogger
from server.app.dns_acceptance import load_cases,write_fixture,measure,verdict,probe
from ogk_agent.dns_proxy import LabResolver,DNSProxy


def answer(rcode='NOERROR',error=None,name='school.example'):
    return {'rcode':rcode,'answers':[{'name':name,'type':'A','value':'192.0.2.10'}] if rcode=='NOERROR' else [],'error':error,'elapsed_ms':0}


def oracle(host,port,name,kind,tcp,timeout):
    if kind=='CNAME':
        target='forcesafesearch.google.com' if name=='www.google.com' else 'restrictmoderate.youtube.com'
        return {'rcode':'NOERROR','answers':[{'name':name,'type':'CNAME','value':target}],'error':None,'elapsed_ms':0}
    if host=='127.0.0.1' and name.startswith('block-'):return answer('NXDOMAIN')
    return answer(name=name)


def cases():
    return [{'hostname':f'block-{i}.example','expected':'block','category':'games'} for i in range(50)]+[{'hostname':f'school-{i}.example','expected':'allow','category':'education'} for i in range(20)]


def test_full_counts_both_protocols_and_safesearch():
    report=measure(cases(),'192.0.2.53',query=oracle)
    assert report['dns_criteria_met'] is True and report['windows_acceptance'] is False
    assert report['scope']=='CONTROLLED_LAB' and len(report['cases'])==140
    assert len(report['safesearch'])==4
    assert all(row['block_rate_percent']==100 and row['education_false_positives']==0 for row in report['summary'].values())


def test_nonexistent_baseline_never_credits_a_block():
    case={'expected':'block','hostname':'school.example'}
    assert verdict(case,answer('NXDOMAIN'),answer('NXDOMAIN'))=='INCONCLUSIVE'
    assert verdict(case,answer(error='TimeoutError'),answer('NXDOMAIN'))=='INCONCLUSIVE'
    def nonexistent(*args):return answer('NXDOMAIN')
    report=measure(cases(),'192.0.2.53',query=nonexistent)
    assert report['dns_criteria_met'] is False
    assert report['summary']['udp']['blocked_passed']==0
    assert report['summary']['udp']['inconclusive']==70


def test_unrelated_answer_does_not_prove_resolution():
    case={'expected':'block','hostname':'games.example'}
    assert verdict(case,answer(name='unrelated.example'),answer('NXDOMAIN'))=='INCONCLUSIVE'
    case['expected']='allow'
    assert verdict(case,answer(name='games.example'),answer(name='unrelated.example'))=='FAIL'


def test_insufficient_dataset_false_positive_and_wrong_safesearch_fail():
    assert not measure(cases()[:10],'192.0.2.53',query=oracle)['dns_criteria_met']
    def blocked_school(host,port,name,kind,tcp,timeout):
        if host=='127.0.0.1' and name=='school-0.example':return answer('NXDOMAIN')
        return oracle(host,port,name,kind,tcp,timeout)
    report=measure(cases(),'192.0.2.53',query=blocked_school)
    assert not report['dns_criteria_met'] and report['summary']['udp']['education_false_positives']==1
    def no_safesearch(host,port,name,kind,tcp,timeout):return answer() if kind=='CNAME' else oracle(host,port,name,kind,tcp,timeout)
    assert not measure(cases(),'192.0.2.53',query=no_safesearch)['dns_criteria_met']


def test_rubric_95_percent_threshold_is_not_rounded_up():
    for failures,expected in ((2,True),(3,False)):
        def misses(host,port,name,kind,tcp,timeout):
            if host=='127.0.0.1' and name in {f'block-{i}.example' for i in range(failures)}:return answer()
            return oracle(host,port,name,kind,tcp,timeout)
        assert measure(cases(),'192.0.2.53',query=misses)['dns_criteria_met'] is expected


def test_fixture_csv_and_validation_never_overwrite(tmp_path):
    path=tmp_path/'cases.csv';write_fixture(path)
    loaded=load_cases(path)
    assert len(loaded)==70 and sum(row['category']=='education' for row in loaded)==20
    with pytest.raises(FileExistsError):write_fixture(path)
    with pytest.raises(ValueError,match='differ'):measure(cases(),'127.0.0.1')
    path.write_text('hostname,expected,category\nhttps://school.example/path,allow,education\n',encoding='utf-8')
    with pytest.raises(ValueError):load_cases(path)
    path.write_text('hostname,expected,category\nschool.example,allow,education\nschool.example,allow,education\n',encoding='utf-8')
    with pytest.raises(ValueError,match='Duplicate'):load_cases(path)


def free_port():
    for _ in range(20):
        # Let Windows choose a usable TCP port first. UDP's ephemeral allocator
        # can repeatedly choose a range reserved for TCP (e.g. by Hyper-V).
        with socket.socket() as tcp,socket.socket(type=socket.SOCK_DGRAM) as udp:
            tcp.bind(('127.0.0.1',0));port=tcp.getsockname()[1]
            try:udp.bind(('127.0.0.1',port))
            except OSError:continue
            return port
    raise AssertionError('No shared UDP/TCP port')


class Baseline(BaseResolver):
    def resolve(self,request,handler):
        reply=request.reply();reply.add_answer(RR(request.q.qname,QTYPE.A,rdata=A('192.0.2.10')));return reply


def test_real_loopback_wire_50_20_udp_tcp_no_external_dns(tmp_path):
    baseline_port=free_port();proxy_port=free_port()
    while proxy_port==baseline_port:proxy_port=free_port()
    servers=[DNSServer(Baseline(),address='127.0.0.1',port=baseline_port,tcp=tcp,logger=DNSLogger(log='-request,-reply,-truncated,-error',prefix=False)) for tcp in (False,True)]
    fixture=tmp_path/'cases.csv';write_fixture(fixture);rows=load_cases(fixture)
    categories={row['hostname']:row['category'] for row in rows}
    def forward(request,tcp):return DNSRecord.parse(request.send('127.0.0.1',baseline_port,tcp=tcp,timeout=1))
    proxy=DNSProxy(LabResolver(lambda:({'safe_search':True},True),'192.0.2.53',categories=categories,forward=forward),port=proxy_port)
    for server in servers:server.start_thread()
    proxy.start()
    try:
        result=measure(rows,'127.0.0.1',baseline_port=baseline_port,proxy_port=proxy_port)
        assert result['dns_criteria_met'] is True
        assert result['scope']=='CONTROLLED_LAB' and not result['windows_acceptance']
    finally:
        proxy.stop()
        for server in servers:server.stop();server.server.server_close()
