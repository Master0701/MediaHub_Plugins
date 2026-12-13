"""Explicit local Windows microphone adapter; no capture at import or Node startup.
Callers must supply a live authorization callback and synchronous notification.
Never return PCM until waveInClose succeeds. No automatic device or runtime setup.
"""
import ctypes as C
from ctypes import wintypes as W
import statistics, struct, time
from threading import Lock
from .capture import RATE, FRAME, CaptureSettings, SpeechEnd, ContinuousCapture, require
from .wake_word import FRAME_BYTES
_lock=Lock()
_quarantine=[]

class CaptureCancelled(RuntimeError): pass
class WakeIdleTimeout(RuntimeError): pass
class CaptureCleanupError(RuntimeError): pass

def _authorize(allowed):
    if not allowed(): raise CaptureCancelled('capture not authorized or cancelled')


class WAVEFORMAT(C.Structure):
    _pack_=2
    _fields_=[('tag',W.WORD),('channels',W.WORD),('rate',W.DWORD),('avg',W.DWORD),('align',W.WORD),('bits',W.WORD),('extra',W.WORD)]
class WAVEHDR(C.Structure):
    _fields_=[('data',C.c_void_p),('length',W.DWORD),('recorded',W.DWORD),('user',C.c_size_t),('flags',W.DWORD),('loops',W.DWORD),('next',C.c_void_p),('reserved',C.c_size_t)]
class CAPS(C.Structure):
    _fields_=[('mid',W.WORD),('pid',W.WORD),('version',W.DWORD),('name',W.WCHAR*32),('formats',W.DWORD),('channels',W.WORD),('reserved',W.WORD)]
def winmm():
    api=C.WinDLL('winmm')
    for name,args in {
        'waveInGetNumDevs':[], 'waveInGetDevCapsW':[C.c_size_t,C.POINTER(CAPS),W.UINT],
        'waveInOpen':[C.POINTER(C.c_void_p),W.UINT,C.POINTER(WAVEFORMAT),C.c_size_t,C.c_size_t,W.DWORD],
        'waveInPrepareHeader':[C.c_void_p,C.POINTER(WAVEHDR),W.UINT],
        'waveInAddBuffer':[C.c_void_p,C.POINTER(WAVEHDR),W.UINT],
        'waveInUnprepareHeader':[C.c_void_p,C.POINTER(WAVEHDR),W.UINT],
        'waveInStart':[C.c_void_p], 'waveInReset':[C.c_void_p], 'waveInClose':[C.c_void_p],
    }.items():
        fn=getattr(api,name); fn.argtypes=args; fn.restype=W.UINT
    return api

def mic_devices(api):
    devices=[]
    for i in range(api.waveInGetNumDevs()):
        caps=CAPS(); rc=api.waveInGetDevCapsW(i,C.byref(caps),C.sizeof(caps))
        if rc==0: devices.append({'id':i,'name':caps.name,'channels':caps.channels})
    return devices

def _record(api,device,settings,allowed,notify):
    handle=C.c_void_p(); fmt=WAVEFORMAT(1,1,RATE,RATE*2,2,16,0)
    prepared=[]; buffers=[]; opened=False; cleanup=[]
    def check(code, name):
        if code: raise RuntimeError(name+' MMRESULT='+str(code))
    detector=SpeechEnd(settings)
    try:
        _authorize(allowed)
        check(api.waveInOpen(C.byref(handle),device if device>=0 else 0xffffffff,C.byref(fmt),0,0,0),'waveInOpen'); opened=True
        for _ in range(8):
            raw=C.create_string_buffer(FRAME); hdr=WAVEHDR(); hdr.data=C.addressof(raw); hdr.length=FRAME
            buffers.append((raw,hdr))
            check(api.waveInPrepareHeader(handle,C.byref(hdr),C.sizeof(hdr)),'waveInPrepareHeader'); prepared.append(hdr)
            check(api.waveInAddBuffer(handle,C.byref(hdr),C.sizeof(hdr)),'waveInAddBuffer')
        notify("calibrating")
        check(api.waveInStart(handle),'waveInStart')
        deadline=time.monotonic()+10+settings.max_frames/10+4; index=0; done=False
        while time.monotonic()<deadline and not done:
            _authorize(allowed)
            raw,hdr=buffers[index]
            if not hdr.flags & 1:
                time.sleep(.005); continue
            require(hdr.recorded==FRAME,'incomplete microphone frame')
            require(not all(h.flags & 1 for _,h in buffers),"microphone queue exhausted; possible audio gap")
            event=detector.feed(raw.raw[:hdr.recorded]); hdr.recorded=0
            if event=='calibrated': notify("ready")
            elif event=='speech': notify("speech")
            elif event=='done': done=True; break
            check(api.waveInAddBuffer(handle,C.byref(hdr),C.sizeof(hdr)),'waveInAddBuffer')
            index=(index+1)%len(buffers)
        require(done,'microphone deadline exceeded')
        data=detector.result()
    finally:
        if opened:
            rc=api.waveInReset(handle)
            if rc: cleanup.append('reset='+str(rc))
            for hdr in prepared:
                rc=api.waveInUnprepareHeader(handle,C.byref(hdr),C.sizeof(hdr))
                if rc: cleanup.append('unprepare='+str(rc))
            rc=api.waveInClose(handle)
            if rc: cleanup.append('close='+str(rc))
        if cleanup:
            # Keep native buffers alive if the driver has not confirmed release.
            _quarantine.append((handle, buffers, prepared))
            raise CaptureCleanupError('microphone closure not confirmed; restart local capture process')
        notify("closed")
    samples=struct.unpack('<'+'h'*(len(data)//2),data)
    return data,{'device':device,'seconds_recorded':len(data)/(RATE*2),'stop_reason':detector.reason,'noise_rms':round(statistics.median(detector.noise),2),'threshold_rms':round(detector.threshold,2),'peak':max(abs(x) for x in samples),'clipped_samples':sum(abs(x)>=32760 for x in samples),'microphone_closed':True,
        'manual_pre_buffer_seconds':detector.pre_count/10,'manual_voiced_seconds':detector.voiced/10,
        'manual_final_silence_seconds':detector.silent/10,'manual_rms_max':round(detector.rms_max,2)}

def _record_continuous(api,device,wake_gate,ticket,settings,allowed,notify):
    handle=C.c_void_p(); fmt=WAVEFORMAT(1,1,RATE,RATE*2,2,16,0)
    prepared=[]; buffers=[]; opened=False; cleanup=[]
    def check(code, name):
        if code: raise RuntimeError(name+' MMRESULT='+str(code))
    capture=ContinuousCapture(settings); opened_count=0
    try:
        _authorize(allowed)
        check(api.waveInOpen(C.byref(handle),device if device>=0 else 0xffffffff,C.byref(fmt),0,0,0),'waveInOpen'); opened=True; opened_count+=1
        for _ in range(16):
            raw=C.create_string_buffer(FRAME); hdr=WAVEHDR(); hdr.data=C.addressof(raw); hdr.length=FRAME
            buffers.append((raw,hdr))
            check(api.waveInPrepareHeader(handle,C.byref(hdr),C.sizeof(hdr)),'waveInPrepareHeader'); prepared.append(hdr)
            check(api.waveInAddBuffer(handle,C.byref(hdr),C.sizeof(hdr)),'waveInAddBuffer')
        notify("calibrating")
        check(api.waveInStart(handle),'waveInStart')
        deadline=time.monotonic()+60; index=0; done=False
        while time.monotonic()<deadline and not done:
            _authorize(allowed)
            raw,hdr=buffers[index]
            if not hdr.flags & 1:
                time.sleep(.005); continue
            require(hdr.recorded==FRAME,'incomplete microphone frame')
            # A full queue is treated as possible overrun, rather than silently losing words.
            require(not all(h.flags & 1 for _,h in buffers),'microphone queue exhausted; possible audio gap (16/16 buffers completed)')
            data=raw.raw[:hdr.recorded]; hdr.recorded=0
            check(api.waveInAddBuffer(handle,C.byref(hdr),C.sizeof(hdr)),'waveInAddBuffer')
            index=(index+1)%len(buffers)
            event=capture.feed(data,lambda frame:wake_gate.feed(ticket,frame))
            if event=='ready':
                notify("ready")
            elif event=='wake':
                notify("wake")
                deadline=time.monotonic()+settings.max_frames/10+4
            elif event=='done': done=True
        if not capture.hit: raise WakeIdleTimeout('wake listening window expired')
        require(done,'continuous microphone deadline exceeded')
        data=capture.result()
    finally:
        if opened:
            rc=api.waveInReset(handle)
            if rc: cleanup.append('reset='+str(rc))
            for hdr in prepared:
                rc=api.waveInUnprepareHeader(handle,C.byref(hdr),C.sizeof(hdr))
                if rc: cleanup.append('unprepare='+str(rc))
            rc=api.waveInClose(handle)
            if rc: cleanup.append('close='+str(rc))
        if cleanup:
            # Keep native buffers alive if the driver has not confirmed release.
            _quarantine.append((handle, buffers, prepared))
            raise CaptureCleanupError('microphone closure not confirmed; restart local capture process')
        notify("closed")
    samples=struct.unpack('<'+'h'*(len(data)//2),data)
    evidence={'device':device,'seconds_recorded':len(data)/(RATE*2),'stop_reason':capture.reason,
              'noise_rms':round(statistics.median(capture.noise),2),'threshold_rms':round(capture.threshold,2),
              'peak':max(abs(x) for x in samples),'clipped_samples':sum(abs(x)>=32760 for x in samples),
              'microphone_closed':True,'microphone_open_count':opened_count,'pre_trigger_buffer_seconds':capture.pre_count/10,
              'frames_scored':capture.scored,'post_trigger_frames':capture.after,'detected':True,
              'continuous_capture':True,'scoring_stopped_at_trigger':True}
    return data,evidence


def capture_microphone(device, *, allowed, notify=lambda event:None, settings=None,
                       wake_gate=None, ticket=None, api=None):
    """One manual or wake utterance; authorization checked before open and per block.
    For wake mode the caller owns the verified WakeGate and its lifetime.
    The authorization callback must accept the live ARMED->LISTENING transition.
    A subsequent call requires a new explicit authorization by the caller.
    """
    if type(device) is not int or device < -1: raise ValueError('invalid device')
    if not callable(allowed) or not callable(notify): raise TypeError('callbacks required')
    if (wake_gate is None) != (ticket is None): raise ValueError('wake gate and ticket must be paired')
    if settings is None: settings=CaptureSettings()
    if not isinstance(settings,CaptureSettings): raise TypeError('CaptureSettings required')
    if not _lock.acquire(blocking=False): raise RuntimeError('microphone busy')
    try:
        if _quarantine: raise CaptureCleanupError('microphone cleanup uncertain; restart local capture process')
        require(allowed(),'capture not authorized')
        api=winmm() if api is None else api
        if wake_gate is None: return _record(api,device,settings,allowed,notify)
        # Warm the actual isolated scorer with silence BEFORE waveInOpen, as in VA-005f.2.
        # Never pass a synthetic activation on to microphone capture.
        notify('wake_preparing')
        require(not wake_gate.feed(ticket, bytes(FRAME_BYTES)), 'unexpected activation on wake warmup silence')
        _authorize(allowed)
        notify('wake_prepared')
        _authorize(allowed)
        return _record_continuous(api,device,wake_gate,ticket,settings,allowed,notify)
    finally:
        _lock.release()
