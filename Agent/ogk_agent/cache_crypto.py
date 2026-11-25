"""Authenticated per-value encryption with a current-user DPAPI-protected key."""
import base64
import ctypes
import os
import sys
from pathlib import Path
from ctypes import wintypes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def dpapi(data,protect=True):
    if sys.platform!='win32': raise RuntimeError('DPAPI requires Windows; set OGK_CACHE_KEY explicitly on other systems')
    class Blob(ctypes.Structure):
        _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
    buffer=ctypes.create_string_buffer(data)
    source=Blob(len(data),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
    library=ctypes.WinDLL('crypt32',use_last_error=True)
    function=library.CryptProtectData if protect else library.CryptUnprotectData
    function.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    function.restype=wintypes.BOOL
    if not function(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    try: return ctypes.string_at(target.pbData,target.cbData)
    finally: kernel.LocalFree(target.pbData)


def cache_key(path):
    explicit=os.getenv('OGK_CACHE_KEY','')
    if explicit:
        try: key=bytes.fromhex(explicit)
        except ValueError: raise RuntimeError('OGK_CACHE_KEY must be a 64-character hex value')
        if len(key)!=32: raise RuntimeError('OGK_CACHE_KEY must be a 64-character hex value')
        return key
    key_path=Path(str(path)+'.key.dpapi')
    if key_path.exists(): return dpapi(key_path.read_bytes(),False)
    key=AESGCM.generate_key(bit_length=256)
    wrapped=dpapi(key)
    try:
        with key_path.open('xb') as stream: stream.write(wrapped)
    except FileExistsError: return dpapi(key_path.read_bytes(),False)
    return key


class CacheCipher:
    prefix='ogk-aesgcm-v1:'
    def __init__(self,key): self.aes=AESGCM(key)
    def encode(self,value,context):
        nonce=os.urandom(12)
        ciphertext=self.aes.encrypt(nonce,value.encode('utf-8'),context.encode())
        return self.prefix+base64.b64encode(nonce+ciphertext).decode('ascii')
    def decode(self,value,context,legacy=False):
        if not value.startswith(self.prefix):
            if legacy: return value
            raise ValueError('Unencrypted cache record refused')
        raw=base64.b64decode(value[len(self.prefix):],validate=True)
        return self.aes.decrypt(raw[:12],raw[12:],context.encode()).decode('utf-8')
