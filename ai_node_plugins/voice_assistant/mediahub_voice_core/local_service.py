"""Trusted local-only microphone service. No activation via network jobs."""
from contextlib import contextmanager
import math
import struct
import time
from threading import Event, Lock, Thread, current_thread
from uuid import uuid4
from .capture import CaptureSettings
from .dialog import Dialog
from .local_session import LocalSession
from .piper_tts import PcmAudio
from .node_dialog import history_window, validate_history
from .providers import windows_playback
from .settings import VoiceSettings, ProviderAvailability
from .voice_control import Phase
from .windows_capture import capture_microphone, CaptureCleanupError
from .wake_word import WakeCleanupError

class LocalVoiceService:
    def __init__(self, controller, node_dialog, piper, dialog_lock, *, capture=capture_microphone, playback=windows_playback):
        self.controller=controller
        self.node_dialog=node_dialog
        self.piper=piper
        self.dialog_lock=dialog_lock
        self.capture=capture
        self.playback=playback
        self._guard=Lock()
        self._thread=None
        self._stop=Event()
        self._fault=False
        self._last='off'
        self._local_error=None
        self._mode='off'
        self._turns=0
        self._visual_audio=None
        # Opt-in, local chat transport only. No raw audio, no general status/job exposure.
        self._chat_session=None
        self._chat_events=[]
        self._chat_sequence=0
        self._chat_history=[]
        self._chat_ack=0

    def chat_events(self, session, after, history=None):
        with self._guard:
            if session is None or session!=self._chat_session:
                return {'matched':False,'running':False,'events':[]}
            if type(after) is not int or not self._chat_ack<=after<=self._chat_sequence:
                raise ValueError('invalid_chat_cursor')
            # The bridge acknowledges only after a committed SQLite transaction.
            if history is not None:
                snapshot=validate_history(history)
            else:
                snapshot=history_window(self._chat_history+self._event_history([e for e in self._chat_events if e['seq']<=after]))
            self._chat_history=snapshot
            self._chat_ack=after
            self._chat_events=[e for e in self._chat_events if e['seq']>after]
            return {'matched':True,'running':bool(self._thread and self._thread.is_alive()),
                    'mode':self._mode,'last_result':self._last,'events':[dict(e) for e in self._chat_events]}

    @staticmethod
    def _event_history(events):
        return [dict(role=role,content=e[key]) for e in events for role,key in (('user','text'),('assistant','answer'))]

    def status(self):
        with self._guard:
            return {'running': self._thread is not None and self._thread.is_alive(),
                    'mode':self._mode,'last_result':self._last,'turns':self._turns,
                    'cleanup_uncertain':self._fault}

    def playback_visual(self):
        """Local-only, approximate output envelope; no PCM leaves this service."""
        with self._guard:
            current=self._visual_audio
        if current is None:
            return {'playing':False,'level':0}
        started,audio=current
        # Sample the current 100 ms of the synthesized audio. No microphone loopback.
        offset=max(0,int((time.monotonic()-started)*audio.rate))
        end=min(len(audio.pcm)//2,offset+max(1,audio.rate//10))
        samples=[struct.unpack_from('<h',audio.pcm,i*2)[0] for i in range(offset,end,8)]
        rms=math.sqrt(sum(v*v for v in samples)/len(samples)) if samples else 0
        return {'playing':True,'level':min(100,round(rms/32768*240))}

    def _play_with_visual(self, audio):
        if not isinstance(audio,PcmAudio):
            return self.playback(audio)
        with self._guard:
            self._visual_audio=(time.monotonic(),audio)
        try:
            return self.playback(audio)
        finally:
            with self._guard:
                self._visual_audio=None

    def diagnostic_error(self):
        """Local host only. Deliberately excluded from the public status job."""
        with self._guard:
            return self._local_error

    def start(self, activity, device, settings, *, wake_factory=None, capture_settings=None, wake_close=None, chat_session=None, chat_history=None):
        """Caller holds a local activity admission while starting this service."""
        if not isinstance(settings,VoiceSettings) or settings.manual == settings.wake_word_enabled:
            raise ValueError('choose one local activation mode')
        if settings.language!='de': raise ValueError('unsupported local language')
        if type(device) is not int or device < -1: raise ValueError('invalid device')
        if (wake_factory is not None) != settings.wake_word_enabled: raise ValueError('wake configuration mismatch')
        if wake_close is not None and (wake_factory is None or not callable(wake_close)):
            raise ValueError('invalid wake cleanup callback')
        if capture_settings is None: capture_settings=CaptureSettings()
        if not isinstance(capture_settings,CaptureSettings): raise TypeError('CaptureSettings required')
        if not callable(getattr(activity,'try_begin_local_job',None)) or not callable(getattr(activity,'end_job',None)):
            raise ValueError('local lifecycle admission unavailable')
        if chat_session is not None and (not isinstance(chat_session,str) or len(chat_session)!=32 or any(c not in '0123456789abcdef' for c in chat_session)):
            raise ValueError('invalid_chat_session')
        if chat_session is None and chat_history is not None: raise ValueError('history_requires_chat_session')
        initial=[] if chat_history is None else validate_history(chat_history)
        with self._guard:
            if self._chat_events:
                raise RuntimeError('previous_chat_events_pending')
            if self._fault or (self._thread is not None and self._thread.is_alive()): raise RuntimeError('local_voice_busy_or_uncertain')
            self._chat_session=chat_session; self._chat_events=[]; self._chat_sequence=0
            self._chat_history=initial; self._chat_ack=0
            self._stop.clear(); self._turns=0; self._last='starting'; self._local_error=None; self._mode='wake' if settings.wake_word_enabled else 'manual'
            self.controller.set_availability(ProviderAvailability(True,True,True,wake_factory is not None,settings.tts_enabled))
            self.controller.configure(settings)
            self._thread=Thread(target=self._run,args=(activity,device,settings,wake_factory,capture_settings,wake_close),name='mediahub-local-voice',daemon=True)
            try: self._thread.start()
            except BaseException:
                self.controller.configure(VoiceSettings()); self._mode='off'; self._thread=None; raise

    def _run(self, activity, device, settings, wake_factory, capture_settings, wake_close):
        job_id=None
        @contextmanager
        def admission():
            nonlocal job_id
            if self._stop.is_set() or not self.dialog_lock.acquire(blocking=False):
                yield False; return
            admitted=False
            try:
                admitted=activity.try_begin_local_job()
                if not admitted:
                    yield False; return
                job_id='local-voice-'+uuid4().hex
                # Fresh registry lookup after capture, inside lifecycle protection.
                self.node_dialog.worker('mediahub.speech_to_text','speech_to_text')
                self.node_dialog.worker('mediahub.interaktions_ki','chat')
                yield not self._stop.is_set()
            finally:
                job_id=None
                try:
                    if admitted: activity.end_job()
                finally: self.dialog_lock.release()
        completed_pair=None
        def answer(text):
            nonlocal completed_pair
            with self._guard:
                context=history_window(self._chat_history+self._event_history(self._chat_events)) if self._chat_session is not None else []
            # Do not hold the service lock during inference.
            output=self.node_dialog.answer(text,job_id,local=True,**({'history':context} if context else {}))
            completed_pair=(text,output)
            return output
        dialog=Dialog(self.controller,
            transcribe=lambda raw:self.node_dialog.transcribe(PcmAudio(16000,raw).wav_bytes(),job_id,local=True),
            chat=answer,
            synthesize=lambda text:self.piper.synthesize(text),playback=self._play_with_visual)
        session=LocalSession(dialog,capture=self.capture)
        try:
            while not self._stop.is_set():
                with self._guard:
                    if self._chat_session is not None and len(self._chat_events)>=64:
                        self._last='chat_backlog_full'; break
                completed_pair=None
                result=session.turn(device,wake_factory=wake_factory,settings=capture_settings,admission=admission)
                with self._guard:
                    self._last=result
                    if result in ('played','clarification_played','text_only','clarification_text_only'): self._turns+=1
                    if self._chat_session is not None and completed_pair is not None and result in ('played','text_only'):
                        self._chat_sequence+=1
                        self._chat_events.append({'seq':self._chat_sequence,'text':completed_pair[0],'answer':completed_pair[1]})
                if not settings.wake_word_enabled or result not in ('idle_timeout','played','clarification_played','text_only','clarification_text_only'):
                    break
                # Fresh capture only while explicitly enabled, never during playback.
                if self._stop.wait(.15): break
        except (CaptureCleanupError, WakeCleanupError) as exc:
            with self._guard:
                self._fault=True; self._last='cleanup_uncertain'
                self._local_error=type(exc).__name__+': '+str(exc)[:1000]
        except Exception as exc:
            with self._guard:
                self._last='failed'
                self._local_error=type(exc).__name__+': '+str(exc)[:1000]
        finally:
            try:
                if wake_close is not None: wake_close()
            except Exception as exc:
                with self._guard:
                    self._fault=True; self._last='cleanup_uncertain'
                    self._local_error=type(exc).__name__+': '+str(exc)[:1000]
            self.controller.configure(VoiceSettings())
            with self._guard: self._mode='off'

    def stop(self, timeout=60):
        """Cancel capture, suppress later stages and wait for actual closure.
        Never claim success on timeout or uncertain native release.
        """
        with self._guard:
            thread=self._thread
            self._stop.set()
            self.controller.configure(VoiceSettings())
        if thread is not None:
            if thread is current_thread(): raise RuntimeError('local_voice_self_join')
            thread.join(timeout)
            if thread.is_alive(): raise RuntimeError('local_voice_stop_timeout')
        with self._guard:
            if self._fault: raise RuntimeError('local_voice_cleanup_uncertain')
            self._thread=None; self._mode='off'
