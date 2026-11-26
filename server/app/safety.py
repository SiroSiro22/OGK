"""Operator-controlled safety exceptions cannot be removed by a dashboard policy."""
import os
import re
import json
from pathlib import Path


def hostname(value):
    if not isinstance(value,str):raise ValueError('Safety exceptions must be hostnames')
    name=value.strip().rstrip('.').lower().encode('idna').decode('ascii')
    if len(name)>253 or '.' not in name or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in name.split('.')):raise ValueError('Safety exceptions must be hostnames, not URLs')
    return name


def safety_profile():
    """Operator-approved local manifest; no website discovery or network requests."""
    groups={'schools':[],'emergency_services':[]}
    path=os.getenv('OGK_SAFETY_MANIFEST','')
    if path:
        source=Path(path)
        with source.open('rb') as stream:raw=stream.read(16385)
        if len(raw)>16384:raise ValueError('Safety manifest is too large')
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)-set(groups):raise ValueError('Safety manifest only accepts schools and emergency_services')
        for key in groups:
            values=data.get(key,[])
            if not isinstance(values,list) or len(values)>64:raise ValueError('Safety manifest groups must contain at most 64 hostnames')
            groups[key]=sorted({hostname(value) for value in values})
    # A fixture cannot count as a real school's or emergency service's address.
    fixture=lambda name:name.endswith(('.example','.test','.invalid','.localhost')) or any(name==root or name.endswith('.'+root) for root in ('example.com','example.net','example.org'))
    ready=all(any(not fixture(name) for name in groups[key]) for key in groups)
    return {**groups,'configured':bool(path),'real_domains_configured':ready,'verification':'operator review required; configuration is not Windows acceptance'}


def permanent_domains():
    # .example is a lab school placeholder, not a claim about a real institution.
    domains={'tongdai111.vn','school.example'}
    profile=safety_profile()
    domains.update(profile['schools']);domains.update(profile['emergency_services'])
    raw=os.getenv('OGK_ALWAYS_ALLOW_DOMAINS','')
    if len(raw)>8192:raise ValueError('Safety domain configuration is too large')
    for value in raw.split(','):
        value=value.strip().rstrip('.').lower()
        if not value:continue
        domains.add(hostname(value))
    return sorted(domains)
