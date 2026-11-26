"""Opt-in loopback DNS resolver. Never changes adapter configuration."""
import csv
import ipaddress
import re
import threading
import time
from pathlib import Path

from dnslib import DNSRecord,RR,CNAME,QTYPE,RCODE,DNSError
from dnslib.server import BaseResolver,DNSServer,DNSLogger

SAFE_SEARCH={'www.google.com':'forcesafesearch.google.com','www.youtube.com':'restrictmoderate.youtube.com','m.youtube.com':'restrictmoderate.youtube.com','youtubei.googleapis.com':'restrictmoderate.youtube.com','youtube.googleapis.com':'restrictmoderate.youtube.com'}
PERMANENT_ALLOW={'tongdai111.vn'}
DEFAULT_ACTIONS={'education':'allow','entertainment':'allow','social':'block','games':'block','age_inappropriate':'block','unclassified':'allow'}


def normalize(host):
    name=host.rstrip('.').lower().encode('idna').decode('ascii')
    if not name or len(name)>253 or any(not re.fullmatch(r'[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?',label) for label in name.split('.')): raise ValueError('Invalid hostname')
    return name


def matches(host,domain):
    return host==domain or host.endswith('.'+domain)


def classification(path=None):
    path=path or Path(__file__).resolve().parents[2]/'shared'/'domain_categories.csv'
    with open(path,encoding='utf-8-sig',newline='') as stream:
        return {normalize(row['hostname']):row['category'] for row in csv.DictReader(stream)}


def decide_domain(host,policy,categories,valid=True):
    host=normalize(host)
    if not valid: return 'allow','Policy chưa xác minh hoặc hết hạn'
    if any(matches(host,normalize(domain)) for domain in PERMANENT_ALLOW | set(policy.get('permanent_safe_domains',[])) | set(policy.get('safe_domains',[]))):
        return 'allow','Miền luôn được phép'
    if any(matches(host,normalize(domain)) for domain in policy.get('blocked_domains',[])):
        return 'block','Luật miền của phụ huynh'
    found=next((domain for domain in sorted(categories,key=len,reverse=True) if matches(host,domain)),None)
    category=categories[found] if found else 'unclassified'
    action={**DEFAULT_ACTIONS,**policy.get('category_actions',{})}.get(category,'allow')
    return action,'Nhóm miền: '+category


class LabResolver(BaseResolver):
    def __init__(self,policy_provider,upstream,*,upstream_port=53,categories=None,record=lambda *_:None,notify=lambda _:None,forward=None):
        self.upstream=str(ipaddress.IPv4Address(upstream))
        if self.upstream.startswith('127.') or self.upstream=='0.0.0.0': raise ValueError('Upstream must not point back to the local proxy')
        self.upstream_port=upstream_port;self.provider=policy_provider
        self.categories=classification() if categories is None else categories
        self.record=record;self.notify=notify;self.forward=forward or self._forward
        self.receipts={};self.mutex=threading.Lock()

    def observe(self,kind,subject,message=None):
        if not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+',subject): return
        now=time.monotonic();key=(kind,subject)
        with self.mutex:
            if now-self.receipts.get(key,-60)<60: return
            if len(self.receipts)>=512:
                self.receipts={key:value for key,value in self.receipts.items() if now-value<60}
                if len(self.receipts)>=512: return
            self.receipts[key]=now
        self.record(kind,subject)
        if message: self.notify(message)

    def _forward(self,request,tcp):
        # Client and upstream transports are independent. Some LAN resolvers
        # answer UDP but drop TCP, even for small responses to TCP clients.
        # Prefer UDP upstream; retry TCP only when the answer is truncated.
        response=DNSRecord.parse(request.send(self.upstream,self.upstream_port,tcp=False,timeout=2))
        if response.header.tc:
            response=DNSRecord.parse(request.send(self.upstream,self.upstream_port,tcp=True,timeout=2))
        if response.header.id!=request.header.id or response.q!=request.q or not response.header.qr or response.header.tc:
            raise ValueError('Upstream response mismatch')
        return response

    def resolve(self,request,handler):
        reply=request.reply();reply.header.aa=0;reply.header.ad=0
        if request.header.qr or request.header.opcode or len(request.questions)!=1 or request.q.qclass!=1:
            reply.header.rcode=RCODE.REFUSED;return reply
        try:
            host=normalize(str(request.q.qname))
            policy,valid=self.provider()
            action,reason=decide_domain(host,policy,self.categories,valid)
            # Only a coarse two-label name is queued; never log query packets.
            subject='.'.join(host.split('.')[-2:])[:128]
            if action=='block':
                self.observe('blocked_domain',subject,f"Miền {subject} bị hạn chế: {reason} · Người đặt: {policy.get('updated_by','Phụ huynh')}")
                reply.header.rcode=RCODE.NXDOMAIN;return reply
            if valid: self.observe('domain_query',subject)
            target=SAFE_SEARCH.get(host) if valid and policy.get('safe_search') else None
            if target and request.q.qtype in (QTYPE.A,QTYPE.AAAA,QTYPE.CNAME,QTYPE.HTTPS):
                reply.add_answer(RR(host,QTYPE.CNAME,ttl=60,rdata=CNAME(target)))
                if request.q.qtype in (QTYPE.A,QTYPE.AAAA):
                    response=self.forward(DNSRecord.question(target,QTYPE[request.q.qtype]),handler.protocol=='tcp')
                    if response.header.rcode!=RCODE.NOERROR:
                        reply.header.rcode=response.header.rcode;return reply
                    reply.add_answer(*response.rr)
                return reply
            return self.forward(request,handler.protocol=='tcp')
        except (OSError,ValueError,UnicodeError,DNSError):
            reply.header.rcode=RCODE.SERVFAIL;return reply


class DNSProxy:
    def __init__(self,resolver,port=53):
        if not 1<=port<=65535: raise ValueError('Invalid DNS port')
        self.servers=[]
        try:
            for tcp in (False,True):
                self.servers.append(DNSServer(resolver,address='127.0.0.1',port=port,tcp=tcp,logger=DNSLogger(log='-request,-reply,-truncated,-error',prefix=False)))
        except Exception:
            for server in self.servers: server.server.server_close()
            raise

    def start(self):
        for server in self.servers: server.start_thread()

    def stop(self):
        for server in self.servers:
            server.stop();server.server.server_close()
