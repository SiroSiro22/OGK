"""TLS hostname/CA verification plus pinning before credentials are transmitted."""
import hashlib
import hmac
import http.client
import json
import re
import ssl
import urllib.error
from urllib.parse import urlsplit


class ApiHTTPError(urllib.error.URLError):
    def __init__(self,status):
        self.status=status
        super().__init__('API returned HTTP '+str(status))


def request_json(config,method,path,payload=None):
    base=urlsplit(config.server_url)
    if base.username or base.password or base.query or base.fragment or base.path not in ('','/'):
        raise ValueError('Server URL must contain only scheme, host and port')
    host=base.hostname
    if not host or base.scheme not in ('http','https'): raise ValueError('Invalid server URL')
    if not path.startswith('/') or path.startswith('//'): raise ValueError('Invalid API path')
    if base.scheme=='http':
        if host not in ('127.0.0.1','localhost','::1'): raise ValueError('HTTP is only allowed on loopback; LAN requires HTTPS')
        connection=http.client.HTTPConnection(host,base.port or 80,timeout=4)
    else:
        pin=config.tls_pin.lower().replace(':','')
        if not re.fullmatch('[a-f0-9]{64}',pin): raise ValueError('Set OGK_TLS_CERT_SHA256 to the trusted certificate fingerprint')
        context=ssl.create_default_context(cafile=config.tls_ca_file or None)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        connection=http.client.HTTPSConnection(host,base.port or 443,timeout=4,context=context)
    try:
        connection.connect()
        if base.scheme=='https':
            actual=hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
            if not hmac.compare_digest(actual,pin): raise ValueError('TLS certificate pin mismatch')
        data=json.dumps(payload).encode() if payload is not None else None
        token=(config.cleanup_token or config.device_token) if path.startswith('/api/agent/deletion') else config.device_token
        connection.request(method,path,body=data,headers={'Content-Type':'application/json','X-Device-ID':config.device_id,'X-Device-Token':token,'User-Agent':'OGK-Agent'})
        response=connection.getresponse()
        if not 200<=response.status<300:
            raise ApiHTTPError(response.status)
        encoded=response.read(2*1024*1024+1)
        if len(encoded)>2*1024*1024: raise ValueError('API response is too large')
        result=json.loads(encoded)
        if not isinstance(result,dict): raise ValueError('API response must be an object')
        return result
    except ApiHTTPError:
        raise
    except (OSError,http.client.HTTPException) as exc:
        raise urllib.error.URLError(str(exc)) from exc
    finally:
        connection.close()
