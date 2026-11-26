from types import SimpleNamespace
import socket
import pytest
from dnslib import DNSRecord,RR,A,QTYPE,RCODE
from test_agent import AgentConfig
from test_app import DEVICE_HEADERS
from ogk_agent.dns_proxy import decide_domain,classification,LabResolver,DNSProxy


def fake_forward(request,tcp):
    reply=request.reply();reply.add_answer(RR(request.q.qname,QTYPE.A,ttl=60,rdata=A('192.0.2.10')));return reply


def resolver(policy=None,valid=True,**kwargs):
    return LabResolver(lambda:(policy or {},valid),'192.0.2.53',forward=fake_forward,**kwargs)


def query(engine,name,kind='A',tcp=False):
    return engine.resolve(DNSRecord.question(name,kind),SimpleNamespace(protocol='tcp' if tcp else 'udp'))


def test_allowlist_subdomain_and_suffix_boundaries():
    policy={'safe_domains':['school.example'],'blocked_domains':['example','tongdai111.vn']}
    assert decide_domain('a.school.example',policy,{})[0]=='allow'
    assert decide_domain('fake-school.example',policy,{})[0]=='block'
    assert decide_domain('support.tongdai111.vn',policy,{})[0]=='allow'
    assert decide_domain('badschool.example',{'blocked_domains':['school.example']},{})[0]=='allow'


def test_operator_safety_domains_cannot_be_removed_by_policy(client,monkeypatch):
    monkeypatch.setenv('OGK_ALWAYS_ALLOW_DOMAINS','portal.school.example')
    policy=client.get('/api/children/1/policy').json()
    policy.update(safe_domains=[],blocked_domains=['portal.school.example','tongdai111.vn'],permanent_safe_domains=[])
    saved=client.put('/api/children/1/policy',json=policy).json()
    assert 'portal.school.example' in saved['permanent_safe_domains']
    signed=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    assert decide_domain('sub.portal.school.example',signed,{})[0]=='allow'
    assert decide_domain('tongdai111.vn',signed,{})[0]=='allow'


def test_fixture_200_six_categories_and_50_20_cases():
    categories=classification()
    assert len(categories)==200 and len(set(categories.values()))==6
    blocked=[name for name,category in categories.items() if category in ('age_inappropriate','social','games')][:50]
    education=[name for name,category in categories.items() if category=='education'][:20]
    assert len(blocked)==50 and all(decide_domain('sub.'+name,{},categories)[0]=='block' for name in blocked)
    assert len(education)==20 and all(decide_domain(name,{},categories)[0]=='allow' for name in education)


@pytest.mark.parametrize('tcp',[False,True])
def test_wire_block_allow_and_safesearch(tcp):
    engine=resolver({'blocked_domains':['games.example'],'safe_search':True})
    assert query(engine,'sub.games.example',tcp=tcp).header.rcode==RCODE.NXDOMAIN
    assert query(engine,'school.example',tcp=tcp).rr[0].rdata==A('192.0.2.10')
    response=query(engine,'www.google.com',tcp=tcp)
    assert str(response.rr[0].rdata)=='forcesafesearch.google.com.'
    assert response.rr[1].rdata==A('192.0.2.10')
    assert not response.header.ad
    assert str(query(engine,'www.youtube.com','CNAME',tcp=tcp).rr[0].rdata)=='restrictmoderate.youtube.com.'


def test_failopen_invalid_policy_and_no_data_collection():
    records=[]
    engine=resolver({'blocked_domains':['games.example']},valid=False,record=lambda *args:records.append(args))
    assert query(engine,'games.example').header.rcode==RCODE.NOERROR
    assert not records
    assert not AgentConfig().dns_enabled


def test_sampling_and_minimal_subject():
    records=[];messages=[]
    engine=resolver({'blocked_domains':['games.example']},record=lambda *args:records.append(args),notify=messages.append)
    for _ in range(3):query(engine,'secret-label.games.example')
    assert records==[('blocked_domain','games.example')]
    assert len(messages)==1 and 'secret-label' not in messages[0]


def test_timeout_and_refused_multi_question():
    engine=resolver()
    def timeout(*_):raise socket.timeout()
    engine.forward=timeout
    assert query(engine,'school.example').header.rcode==RCODE.SERVFAIL
    request=DNSRecord.question('school.example');request.add_question(request.q)
    assert engine.resolve(request,SimpleNamespace(protocol='udp')).header.rcode==RCODE.REFUSED
    with pytest.raises(ValueError):LabResolver(lambda:({},True),'127.0.0.1')


def test_udp_tcp_loopback_listener():
    # Windows may reserve different ephemeral ranges for UDP and TCP.
    # Validate both protocols before releasing the test port to the proxy.
    for _ in range(20):
        with socket.socket(type=socket.SOCK_DGRAM) as udp, socket.socket() as tcp:
            udp.bind(('127.0.0.1',0));port=udp.getsockname()[1]
            try:tcp.bind(('127.0.0.1',port))
            except OSError:continue
            break
    else:raise AssertionError('No shared UDP/TCP loopback test port available')
    proxy=DNSProxy(resolver({'blocked_domains':['games.example']}),port=port)
    proxy.start()
    try:
        for tcp in (False,True):
            response=DNSRecord.parse(DNSRecord.question('games.example').send('127.0.0.1',port,tcp=tcp,timeout=2))
            assert response.header.rcode==RCODE.NXDOMAIN
    finally:proxy.stop()


@pytest.mark.parametrize('client_tcp',[False,True])
@pytest.mark.parametrize('truncated',[False,True])
def test_upstream_transport_is_independent_and_retries_tcp_only_on_truncation(monkeypatch,client_tcp,truncated):
    calls=[]
    def send(request,host,port,tcp=False,timeout=2):
        calls.append(tcp)
        response=request.reply()
        if truncated and not tcp:response.header.tc=1
        else:response.add_answer(RR(request.q.qname,QTYPE.A,rdata=A('192.0.2.10')))
        return response.pack()
    monkeypatch.setattr(DNSRecord,'send',send)
    engine=LabResolver(lambda:({},True),'192.0.2.53',categories={})
    response=engine._forward(DNSRecord.question('school.example'),client_tcp)
    assert calls==([False,True] if truncated else [False])
    assert response.rr[0].rdata==A('192.0.2.10') and not response.header.tc


def test_dns_policy_event_and_report(client):
    policy=client.get('/api/children/1/policy').json();policy['safe_search']=True
    policy['category_actions']={'social':'allow'}
    assert client.put('/api/children/1/policy',json=policy).status_code==200
    signed=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    assert signed['safe_search'] is True and signed['category_actions']['social']=='allow'
    assert signed['category_actions']['age_inappropriate']=='block'
    event={'idempotency_key':'dns-event-00000001','event_type':'blocked_domain','subject':'games.example','duration_sec':0}
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=event).status_code==202
    report=client.get('/api/children/1/report').json()
    assert report['top_domains']==[{'name':'games.example','observations':1}]
    assert report['blocked_observations']==1
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=dict(event,subject='https://games.example?q=private')).status_code==422
    policy['blocked_domains']=['https://games.example/private']
    assert client.put('/api/children/1/policy',json=policy).status_code==422
