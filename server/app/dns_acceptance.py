"""Probe an already-running lab DNS proxy. Never changes Windows DNS settings."""
import argparse
import csv
import ipaddress
import json
import time
from datetime import datetime,timezone
from pathlib import Path
from dnslib import DNSRecord,QTYPE,RCODE,DNSError
from .safety import hostname

ROOT=Path(__file__).resolve().parents[2]
CATEGORIES={'education','entertainment','social','games','age_inappropriate','unclassified'}
SAFE_SEARCH={'www.google.com':'forcesafesearch.google.com','www.youtube.com':'restrictmoderate.youtube.com'}


def reserved(name):
    return name.endswith(('.example','.test','.invalid','.localhost')) or any(name==root or name.endswith('.'+root) for root in ('example.com','example.net','example.org'))


def load_cases(path):
    path=Path(path)
    if path.stat().st_size>65536:raise ValueError('Case CSV exceeds 64 KiB')
    with path.open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream)
        if set(reader.fieldnames or [])!={'hostname','expected','category'}:raise ValueError('CSV requires hostname,expected,category')
        rows=[];seen=set()
        for row in reader:
            if None in row or any(value is None for value in row.values()):raise ValueError('Malformed CSV row')
            name=hostname(row['hostname']);expected=row['expected'].strip();category=row['category'].strip()
            if name in seen or expected not in ('allow','block') or category not in CATEGORIES:raise ValueError('Duplicate hostname, invalid expected action or unknown category')
            seen.add(name);rows.append({'hostname':name,'expected':expected,'category':category})
            if len(rows)>200:raise ValueError('At most 200 probe cases are allowed')
    if not rows:raise ValueError('Case CSV is empty')
    return rows


def write_fixture(path):
    with (ROOT/'shared'/'domain_categories.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
    blocked=[row for row in rows if row['default_action']=='block'][:50]
    education=[row for row in rows if row['category']=='education'][:20]
    if len(blocked)!=50 or len(education)!=20:raise ValueError('Fixture needs 50 blocked and 20 education cases')
    with Path(path).open('x',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['hostname','expected','category']);writer.writeheader()
        for row in [*blocked,*education]:writer.writerow({'hostname':row['hostname'],'expected':row['default_action'],'category':row['category']})


def probe(host,port,name,kind,tcp,timeout):
    start=time.monotonic()
    try:
        request=DNSRecord.question(name,kind)
        response=DNSRecord.parse(request.send(host,port,tcp=tcp,timeout=timeout))
        if not response.header.qr or response.header.id!=request.header.id or response.q!=request.q or response.header.opcode!=0:raise ValueError('DNS response does not match query')
        if response.header.tc:raise ValueError('Truncated DNS response')
        result={'rcode':RCODE[response.header.rcode],'answers':[{'name':str(row.rname).rstrip('.').lower(),'type':QTYPE[row.rtype],'value':str(row.rdata).rstrip('.').lower()} for row in response.rr],'error':None}
    except (OSError,ValueError,DNSError,KeyError) as exc:
        # No raw packet, exception text, browser data or credentials enter evidence.
        result={'rcode':None,'answers':[],'error':type(exc).__name__}
    return {**result,'elapsed_ms':round((time.monotonic()-start)*1000,2)}


def verdict(case,baseline,actual):
    positive=lambda result:any(answer['name']==case['hostname'] and answer['type'] in ('A','CNAME') for answer in result['answers'])
    if baseline['error'] or baseline['rcode']!='NOERROR' or not positive(baseline):return 'INCONCLUSIVE'
    if actual['error']:return 'FAIL'
    if case['expected']=='block':return 'PASS' if actual['rcode']=='NXDOMAIN' else 'FAIL'
    return 'PASS' if actual['rcode']=='NOERROR' and positive(actual) else 'FAIL'


def measure(cases,baseline_host,*,proxy_port=53,baseline_port=53,timeout=1.0,query=probe):
    baseline_host=str(ipaddress.IPv4Address(baseline_host))
    if not 1<=proxy_port<=65535 or not 1<=baseline_port<=65535 or not .1<=timeout<=5:raise ValueError('Invalid port or timeout')
    if (baseline_host,baseline_port)==('127.0.0.1',proxy_port):raise ValueError('Baseline resolver must differ from the proxy endpoint')
    results=[];safesearch=[];summary={}
    for tcp in (False,True):
        protocol='tcp' if tcp else 'udp'
        for case in cases:
            baseline=query(baseline_host,baseline_port,case['hostname'],'A',tcp,timeout)
            actual=query('127.0.0.1',proxy_port,case['hostname'],'A',tcp,timeout)
            results.append({**case,'protocol':protocol,'baseline':baseline,'proxy':actual,'verdict':verdict(case,baseline,actual)})
        for name,target in SAFE_SEARCH.items():
            response=query('127.0.0.1',proxy_port,name,'CNAME',tcp,timeout)
            correct=not response['error'] and response['rcode']=='NOERROR' and any(row['name']==name and row['type']=='CNAME' and row['value']==target for row in response['answers'])
            safesearch.append({'hostname':name,'expected_cname':target,'protocol':protocol,'response':response,'verdict':'PASS' if correct else 'FAIL'})
        rows=[row for row in results if row['protocol']==protocol]
        blocked=[row for row in rows if row['expected']=='block'];education=[row for row in rows if row['expected']=='allow' and row['category']=='education']
        passed=sum(row['verdict']=='PASS' for row in blocked)
        rate=passed/len(blocked) if blocked else 0
        complete=len(blocked)>=50 and len(education)>=20
        inconclusive=sum(row['verdict']=='INCONCLUSIVE' for row in rows)
        criteria=complete and not inconclusive and rate>=.95 and all(row['verdict']=='PASS' for row in rows if row['expected']=='allow') and all(row['verdict']=='PASS' for row in safesearch if row['protocol']==protocol)
        summary[protocol]={'blocked_cases':len(blocked),'blocked_passed':passed,'block_rate_percent':round(rate*100,2),'education_cases':len(education),'education_passed':sum(row['verdict']=='PASS' for row in education),'education_false_positives':sum(row['verdict']=='FAIL' and row['proxy']['rcode']=='NXDOMAIN' for row in education),'inconclusive':inconclusive,'dataset_size_sufficient':complete,'dns_criteria_met':criteria}
    return {'schema_version':1,'measured_at':datetime.now(timezone.utc).isoformat(),'proxy':f'127.0.0.1:{proxy_port}','baseline':f'{baseline_host}:{baseline_port}','scope':'CONTROLLED_LAB' if ipaddress.ip_address(baseline_host).is_loopback or any(reserved(row['hostname']) for row in cases) else 'RESOLVER_PROBE','windows_acceptance':False,'note':'DNS wire results only. Does not prove browser SafeSearch, adapter settings, approved classification or Windows enforcement. NXDOMAIN from the baseline is inconclusive, never proof of blocking.','dns_criteria_met':all(row['dns_criteria_met'] for row in summary.values()),'summary':summary,'cases':results,'safesearch':safesearch}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-fixture-cases',type=Path)
    parser.add_argument('--cases',type=Path);parser.add_argument('--baseline')
    parser.add_argument('--proxy-port',type=int,default=53);parser.add_argument('--baseline-port',type=int,default=53)
    parser.add_argument('--timeout',type=float,default=1.0);parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.write_fixture_cases:
        if args.cases or args.baseline or args.output:parser.error('Fixture generation cannot be combined with a measurement')
        write_fixture(args.write_fixture_cases);print('Created 50/20 controlled .example cases. No DNS requests were sent.');return
    if not args.cases or not args.baseline or not args.output:parser.error('Measurement requires --cases, --baseline and --output')
    if args.output.exists():parser.error('Output already exists; choose a new evidence file')
    result=measure(load_cases(args.cases),args.baseline,proxy_port=args.proxy_port,baseline_port=args.baseline_port,timeout=args.timeout)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'scope':result['scope'],'dns_criteria_met':result['dns_criteria_met'],'windows_acceptance':False,'summary':result['summary']},indent=2))
    if not result['dns_criteria_met']:raise SystemExit(1)


if __name__=='__main__':main()
