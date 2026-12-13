"""Thread-safe, local voice-dialog state machine. No audio or tool execution.

The future adapter owns actual capture/STT/chat/TTS. Each completion carries the
phase ticket obtained from a snapshot. Old or duplicated completions are ignored.
Do not treat a capture request as proof that a microphone is available/open.
"""
from dataclasses import dataclass, replace
from enum import Enum
from threading import RLock
from uuid import uuid4

from .settings import ProviderAvailability, VoiceSettings


class Phase(str, Enum):
    OFF = "off"
    ARMED = "armed"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    BLOCKED = "blocked"
    ERROR = "error"
    SUSPENDED = "suspended"
    CLOSED = "closed"


@dataclass(frozen=True)
class Ticket:
    session_id: str
    generation: int
    phase: Phase


@dataclass(frozen=True)
class Snapshot:
    ticket: Ticket
    settings: VoiceSettings
    missing: tuple[str, ...]
    error: str | None

    @property
    def capture_requested(self) -> bool:
        return self.ticket.phase in (Phase.ARMED, Phase.LISTENING)


class VoiceController:
    def __init__(self):
        self._lock = RLock()
        self._settings = VoiceSettings()
        self._availability = ProviderAvailability()
        self._ticket = Ticket(uuid4().hex, 0, Phase.OFF)
        self._wake_session = False
        self._suspended = False
        self._closed = False
        self._error = None

    def _set(self, phase: Phase, error=None):
        self._ticket = Ticket(self._ticket.session_id, self._ticket.generation + 1, phase)
        self._error = error

    def _missing(self):
        return self._availability.missing(self._settings, wake_session=self._wake_session)

    def _settle(self):
        if self._closed:
            self._set(Phase.CLOSED)
        elif self._suspended:
            self._set(Phase.SUSPENDED)
        elif not (self._settings.manual or self._settings.wake_word_enabled):
            self._set(Phase.OFF)
        elif self._missing():
            self._set(Phase.BLOCKED, "provider_unavailable")
        elif self._settings.manual or self._wake_session:
            self._set(Phase.LISTENING)
        else:
            self._set(Phase.ARMED)

    def snapshot(self):
        with self._lock:
            return Snapshot(self._ticket, self._settings, self._missing(), self._error)

    def configure(self, settings: VoiceSettings):
        if not isinstance(settings, VoiceSettings):
            raise TypeError("settings must be VoiceSettings")
        with self._lock:
            if self._closed:
                return self.snapshot()
            self._settings = settings
            self._wake_session = False
            self._settle()
            return self.snapshot()

    def set_availability(self, availability: ProviderAvailability):
        if not isinstance(availability, ProviderAvailability):
            raise TypeError("availability must be ProviderAvailability")
        with self._lock:
            if self._closed:
                return self.snapshot()
            if availability != self._availability:
                self._availability = availability
                # Lost capabilities cancel the current phase; recovered providers
                # require explicit configure/resume, not silent capture restart.
                if self._missing() and not self._suspended:
                    self._wake_session = False
                    self._settle()
            return self.snapshot()

    def _accept(self, ticket, phase):
        return not self._closed and not self._suspended and ticket == self._ticket and self._ticket.phase == phase

    def wake_detected(self, ticket: Ticket):
        with self._lock:
            if not self._accept(ticket, Phase.ARMED) or self._missing():
                return False
            self._wake_session = True
            self._settle()
            return True

    def utterance_ready(self, ticket: Ticket):
        with self._lock:
            if not self._accept(ticket, Phase.LISTENING):
                return False
            self._set(Phase.TRANSCRIBING)
            return True

    def transcription_done(self, ticket: Ticket, text: str):
        if not isinstance(text, str):
            raise TypeError("text must be str")
        with self._lock:
            if not self._accept(ticket, Phase.TRANSCRIBING):
                return False
            # Empty transcription returns to listening without a chat request.
            if text.strip():
                self._set(Phase.THINKING)
            else:
                self._settle()
            return True

    def clarification_ready(self, ticket: Ticket):
        """Reject an unusable transcription without calling the chat provider."""
        with self._lock:
            if not self._accept(ticket, Phase.TRANSCRIBING):
                return False
            if self._settings.tts_enabled:
                self._set(Phase.SPEAKING)
            else:
                self._settle()
            return True

    def chat_done(self, ticket: Ticket, answer: str):
        if not isinstance(answer, str):
            raise TypeError("answer must be str")
        with self._lock:
            if not self._accept(ticket, Phase.THINKING):
                return False
            if self._settings.tts_enabled and answer.strip():
                self._set(Phase.SPEAKING)
            else:
                self._settle()
            return True

    def playback_done(self, ticket: Ticket):
        with self._lock:
            if not self._accept(ticket, Phase.SPEAKING):
                return False
            self._settle()
            return True

    def fail(self, ticket: Ticket):
        with self._lock:
            if ticket != self._ticket or self._ticket.phase not in (
                Phase.ARMED, Phase.LISTENING, Phase.TRANSCRIBING, Phase.THINKING, Phase.SPEAKING
            ):
                return False
            # No exception bodies or conversation content retained in status.
            self._set(Phase.ERROR, "provider_failed")
            return True

    def end_session(self):
        with self._lock:
            if not self._closed:
                self._settings = replace(self._settings, manual=False)
                self._wake_session = False
                self._settle()
            return self.snapshot()

    def suspend(self):
        with self._lock:
            if not self._closed:
                self._suspended = True
                self._wake_session = False
                self._settle()
            return self.snapshot()

    def resume(self):
        """Explicit adapter/user action, not an automatic node wake callback."""
        with self._lock:
            if not self._closed:
                self._suspended = False
                self._settle()
            return self.snapshot()

    def close(self):
        with self._lock:
            if not self._closed:
                self._closed = True
                self._settings = VoiceSettings()
                self._wake_session = False
                self._settle()
            return self.snapshot()
