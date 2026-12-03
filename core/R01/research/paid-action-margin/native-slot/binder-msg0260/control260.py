import ctypes as ct
from freeze260 import live
class Job:
    def __init__(self):
        self.k=ct.WinDLL('kernel32',use_last_error=True)
        self.k.CreateJobObjectW.restype=ct.c_void_p
        self.k.GetCurrentProcess.restype=ct.c_void_p
        self.handle=ct.c_void_p(self.k.CreateJobObjectW(None,None))
        if not self.handle or not self.k.AssignProcessToJobObject(self.handle,ct.c_void_p(self.k.GetCurrentProcess())):raise ct.WinError(ct.get_last_error())
    def seconds(self):
        raw=ct.create_string_buffer(48)
        if not self.k.QueryInformationJobObject(self.handle,1,raw,len(raw),None):raise ct.WinError(ct.get_last_error())
        return sum((ct.c_int64*2).from_buffer(raw))/1e7
