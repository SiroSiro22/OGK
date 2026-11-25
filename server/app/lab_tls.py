"""Generate an explicit local lab certificate; never installs a system trust root."""
import argparse
import hashlib
import ipaddress
import json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def create_certificate(output,hosts=None):
    output=Path(output);cert_path=output/'server.crt';key_path=output/'server.key'
    if cert_path.exists() or key_path.exists(): raise FileExistsError('Certificate/key already exists; use another output directory')
    names=[]
    for host in dict.fromkeys(['localhost','127.0.0.1']+list(hosts or [])):
        try:names.append(x509.IPAddress(ipaddress.ip_address(host)))
        except ValueError:names.append(x509.DNSName(host.encode('idna').decode()))
    key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'OGK lab')])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365)).add_extension(x509.SubjectAlternativeName(names),critical=False).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256()))
    output.mkdir(parents=True,exist_ok=True)
    with key_path.open('xb') as stream:stream.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    with cert_path.open('xb') as stream:stream.write(cert.public_bytes(serialization.Encoding.PEM))
    return {'certificate':str(cert_path.resolve()),'private_key':str(key_path.resolve()),'sha256':hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Create a self-signed OGK lab certificate without modifying trust settings')
    parser.add_argument('--output',default='.local/tls');parser.add_argument('--host',action='append',default=[])
    args=parser.parse_args()
    print(json.dumps(create_certificate(args.output,args.host),indent=2))
