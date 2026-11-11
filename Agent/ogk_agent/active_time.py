"""Pure active-time sampling and Windows metadata-only state adapter."""
import ctypes
import sys


def active_session():
    if sys.platform != 'win32':
        return False
    from ctypes import wintypes
    class LastInput(ctypes.Structure):
        _fields_=[('cbSize',wintypes.UINT),('dwTime',wintypes.DWORD)]
    info=LastInput(); info.cbSize=ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return False
    tick=ctypes.windll.kernel32.GetTickCount() & 0xffffffff
    idle=((tick-info.dwTime)&0xffffffff)/1000
    # An inaccessible input desktop (e.g. Win+L) is never counted as active.
    user32=ctypes.windll.user32
    user32.OpenInputDesktop.restype=wintypes.HANDLE
    user32.SwitchDesktop.argtypes=[wintypes.HANDLE]
    user32.CloseDesktop.argtypes=[wintypes.HANDLE]
    desktop=user32.OpenInputDesktop(0,False,0x0100)
    if not desktop:
        return False
    try:
        unlocked=bool(user32.SwitchDesktop(desktop))
    finally:
        user32.CloseDesktop(desktop)
    return unlocked and idle < 300


class ActiveCounter:
    def __init__(self):
        self.last=None
        self.previous_active=False
        self.previous_subject=None
        self.pending={}

    def sample(self, now, active, subject):
        if self.last is not None:
            elapsed=now-self.last
            # Large gaps (sleep/resume) are not evidence of user activity.
            if 0 <= elapsed <= 10 and active and self.previous_active and self.previous_subject:
                name=self.previous_subject
                self.pending[name]=self.pending.get(name,0)+elapsed
        self.last=now;self.previous_active=active;self.previous_subject=subject

    def drain(self):
        spans=[]
        for name,seconds in list(self.pending.items()):
            whole=int(seconds)
            if whole:
                spans.append((name,whole));self.pending[name]-=whole
        return spans


def schedule_allows(slots, local_time):
    return bool(slots[local_time.weekday()][local_time.hour*2+local_time.minute//30])
