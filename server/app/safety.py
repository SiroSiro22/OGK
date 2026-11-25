"""Operator-controlled safety exceptions cannot be removed by a dashboard policy."""
import os
import re


def permanent_domains():
    # .example is a lab school placeholder, not a claim about a real institution.
    domains={'tongdai111.vn','school.example'}
    raw=os.getenv('OGK_ALWAYS_ALLOW_DOMAINS','')
    if len(raw)>8192:raise ValueError('Safety domain configuration is too large')
    for value in raw.split(','):
        value=value.strip().rstrip('.').lower()
        if not value:continue
        name=value.encode('idna').decode('ascii')
        if len(name)>253 or '.' not in name or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in name.split('.')):raise ValueError('Safety exceptions must be hostnames, not URLs')
        domains.add(name)
    return sorted(domains)
