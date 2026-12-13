"""Bounded local 16 kHz PCM capture logic. No devices, files or network."""
from dataclasses import dataclass
import collections, math, statistics, struct
RATE=16000
FRAME=3200

def require(ok, reason):
    if not ok: raise RuntimeError(reason)

@dataclass(frozen=True)
class CaptureSettings:
    minimum_rms: int = 100
    noise_multiplier: float = 3.0
    silence_frames: int = 12  # 100 ms each
    max_frames: int = 180
    minimum_voiced_frames: int = 5
    manual_pre_frames: int = 15  # 1.5 s, only after explicit activation/calibration
    manual_tail_frames: int = 5  # 0.5 s of final quiet audio
    def __post_init__(self):
        for name, lo, hi in (('minimum_rms',25,5000),('silence_frames',5,30),('max_frames',50,220),('minimum_voiced_frames',3,10),('manual_pre_frames',5,30),('manual_tail_frames',0,10)):
            value=getattr(self,name)
            if type(value) is not int or not lo<=value<=hi: raise ValueError(name)
        n=self.noise_multiplier
        if type(n) not in (int,float) or not math.isfinite(n) or not 1<=n<=8: raise ValueError('noise_multiplier')

class SpeechEnd:
    # Simple amplitude gate, not a learned VAD. Eight quiet frames for noise floor.
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else CaptureSettings()
        if not isinstance(self.settings, CaptureSettings): raise TypeError("CaptureSettings required")
        self.noise=[]; self.threshold=None; self.pre=collections.deque(maxlen=self.settings.manual_pre_frames)
        self.frames=[]; self.voiced=0; self.consecutive=0; self.silent=0; self.waited=0; self.reason=None; self.pre_count=0; self.rms_max=0.0
    def feed(self,data):
        require(isinstance(data,bytes) and len(data)==FRAME,'unexpected PCM block size')
        require(self.reason is None, "capture already complete")
        samples=struct.unpack('<1600h',data)
        rms=math.sqrt(sum(x*x for x in samples)/len(samples))
        if self.threshold is None:
            self.noise.append(rms)
            if len(self.noise)==8:
                self.threshold=max(self.settings.minimum_rms,statistics.median(self.noise)*self.settings.noise_multiplier+45)
                self.pre.clear()
                return 'calibrated'
            return None
        self.rms_max=max(self.rms_max,rms)
        voiced=rms>=self.threshold
        if not self.frames:
            self.waited+=1; self.pre.append(data)
            self.consecutive=self.consecutive+1 if voiced else 0
            if self.consecutive>=2:
                self.frames=list(self.pre); self.pre_count=len(self.frames); self.voiced=self.consecutive
                return 'speech'
            if self.waited>=100: self.reason='no_speech'; return 'done'
            return None
        self.frames.append(data)
        if voiced: self.voiced+=1; self.silent=0
        else: self.silent+=1
        if self.silent>=self.settings.silence_frames:
            if self.voiced>=self.settings.minimum_voiced_frames: self.reason='silence'; return 'done'
            # Ignore a short click and start looking again, bounded by deadline.
            self.frames=[]; self.pre.clear(); self.consecutive=0; self.silent=0; self.voiced=0; self.pre_count=0
        if len(self.frames)>=self.settings.max_frames: self.reason='max_duration'; return 'done'
        return None
    def result(self):
        require(self.reason in ('silence','max_duration') and self.voiced>=self.settings.minimum_voiced_frames,'no usable speech detected')
        trim=max(0,self.silent-self.settings.manual_tail_frames)
        frames=self.frames[:-trim] if trim else self.frames
        return b''.join(frames)

class ContinuousCapture:
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else CaptureSettings()
        if not isinstance(self.settings, CaptureSettings): raise TypeError("CaptureSettings required")
        self.noise=[]; self.threshold=None
        self.ring=collections.deque(maxlen=30)
        self.pending=bytearray(); self.frames=[]; self.scored=0
        self.hit=False; self.after=0; self.silent=0; self.reason=None; self.pre_count=0
    def feed(self,data,score):
        require(isinstance(data,bytes) and len(data)==FRAME,'unexpected PCM block size')
        require(self.reason is None,'capture already complete')
        samples=struct.unpack('<1600h',data)
        rms=math.sqrt(sum(x*x for x in samples)/len(samples))
        if self.threshold is None:
            self.noise.append(rms)
            if len(self.noise)==8:
                self.threshold=max(self.settings.minimum_rms,statistics.median(self.noise)*self.settings.noise_multiplier+45)
                return 'ready'
            return None
        if not self.hit:
            self.ring.append(data); self.pending.extend(data)
            while len(self.pending)>=2560:
                frame=bytes(self.pending[:2560]); del self.pending[:2560]; self.scored+=1
                if score(frame):
                    self.hit=True; self.frames=list(self.ring); self.pre_count=len(self.frames)
                    self.ring.clear(); self.pending.clear()
                    return 'wake'
            return None
        self.frames.append(data); self.after+=1
        self.silent=self.silent+1 if rms<self.threshold else 0
        if self.silent>=self.settings.silence_frames:
            self.reason='silence'; return 'done'
        if self.after>=self.settings.max_frames:
            self.reason='max_duration'; return 'done'
        return None
    def result(self):
        require(self.hit and self.reason in ('silence','max_duration'),'no complete wake utterance')
        # Preserve the wake prefix and all following speech, trim only excess final silence.
        frames=self.frames[:-max(0,self.silent-3)] if self.silent>3 else self.frames
        return b''.join(frames)

