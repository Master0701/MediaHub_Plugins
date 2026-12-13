"""One explicitly initiated local voice turn; repeat only under host ownership.
Not an HTTP endpoint. The host supplies authorized synchronous provider callbacks.
"""
from threading import Lock
from contextlib import nullcontext
from .capture import CaptureSettings
from .voice_control import Phase
from .utterance import TranscriptPolicy
from .windows_capture import capture_microphone, CaptureCancelled, WakeIdleTimeout, CaptureCleanupError

class LocalSession:
    def __init__(self, dialog, *, capture=capture_microphone):
        self.dialog=dialog
        self.controller=dialog.controller
        self.capture=capture
        self._lock=Lock()

    def turn(self, device, *, wake_factory=None, settings=None, notify=lambda event:None, admission=lambda: nullcontext(True)):
        if not self._lock.acquire(blocking=False): return 'busy'
        try:
            start=self.controller.snapshot()
            wake_mode=wake_factory is not None
            expected=Phase.ARMED if wake_mode else Phase.LISTENING
            if start.ticket.phase!=expected or not self.dialog.capture_allowed(start.ticket): return 'stale'
            if not wake_mode and not start.settings.manual: return 'stale'
            if wake_mode and not start.settings.wake_word_enabled: return 'stale'
            if settings is None: settings=CaptureSettings()
            def allowed():
                snap=self.controller.snapshot()
                expected_ticket=snap.ticket
                same=expected_ticket==start.ticket
                triggered=(wake_mode and expected_ticket.session_id==start.ticket.session_id
                           and expected_ticket.generation==start.ticket.generation+1
                           and expected_ticket.phase==Phase.LISTENING)
                return (same or triggered) and self.dialog.capture_allowed(expected_ticket)
            gate=None
            try:
                if wake_mode: gate=wake_factory(self.controller,start.settings)
                audio,evidence=self.capture(device,allowed=allowed,notify=notify,settings=settings,
                                            wake_gate=gate,ticket=start.ticket if wake_mode else None)
            except WakeIdleTimeout:
                return 'idle_timeout' if wake_mode and allowed() else 'cancelled'
            except CaptureCancelled:
                if not allowed(): return 'cancelled'
                raise
            except Exception:
                self.controller.fail(self.controller.snapshot().ticket) if allowed() else None
                raise
            finally:
                if gate is not None:
                    try: gate.close()
                    except Exception:
                        if allowed(): self.controller.fail(self.controller.snapshot().ticket)
                        raise CaptureCleanupError('wake worker closure not confirmed') from None
            if not allowed(): return 'cancelled'
            snap=self.controller.snapshot()
            if (not isinstance(evidence,dict) or evidence.get('microphone_closed') is not True
                or (wake_mode and (evidence.get('detected') is not True or snap.ticket.phase!=Phase.LISTENING))):
                self.controller.fail(snap.ticket)
                return 'capture_unconfirmed'
            with admission() as granted:
                if granted is not True: return 'admission_denied'
                if not allowed(): return 'cancelled'
                result=self.dialog.run(snap.ticket,audio,transcript_policy=TranscriptPolicy(start.settings.wake_word,wake_mode))
            # Re-arm only following successful terminal processing, never after cancellation/error.
            if wake_mode and result in ('played','clarification_played','text_only','clarification_text_only'):
                current=self.controller.snapshot()
                if current.ticket.phase==Phase.LISTENING and current.settings==start.settings:
                    self.controller.end_session()
            return result
        finally:
            self._lock.release()
