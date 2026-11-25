"""Native runtime smoke check; never starts a service, GUI, listener or enforcement."""
import tkinter
import servicemanager
import win32service
import win32security
import psutil
import cryptography
import dnslib
import pystray
import PIL

tcl=tkinter.Tcl()
assert tcl.eval('info library')
print('Tcl, crypto, tray and native service dependencies: OK')
