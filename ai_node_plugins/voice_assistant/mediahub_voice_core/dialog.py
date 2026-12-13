"""VA-005a: local synchronous dialog adapter; injected authorized providers only."""
from threading import Lock
from .voice_control import Phase
from .utterance import CLARIFICATION, TranscriptPolicy


class Dialog:
    def __init__(self, controller, *, transcribe, chat, synthesize, playback):
        self.controller = controller
        self.transcribe = transcribe
        self.chat = chat
        self.synthesize = synthesize
        self.playback = playback
        self._busy = Lock()

    def capture_allowed(self, ticket):
        # A capture producer must check this for every frame and discard old frames.
        snap = self.controller.snapshot()
        return (not self._busy.locked() and snap.ticket == ticket
                and snap.capture_requested)

    def run(self, ticket, audio, *, transcript_policy=None):
        """Consume an already captured utterance, never open a microphone or route jobs.

        Callbacks are trusted, synchronous and must enforce their own deadlines,
        authorization and cancellation. Playback returns only after output stops.
        """
        if not self._busy.acquire(blocking=False):
            return 'busy'
        try:
            if not self.controller.utterance_ready(ticket):
                return 'stale'
            next_ticket = self.controller.snapshot().ticket
            if next_ticket.generation != ticket.generation + 1 or next_ticket.phase != Phase.TRANSCRIBING:
                return 'cancelled'
            ticket = next_ticket
            text = self.transcribe(audio)
            if transcript_policy is not None:
                if not isinstance(transcript_policy, TranscriptPolicy):
                    raise TypeError('local transcript policy required')
                text = transcript_policy(text)
                if text is None:
                    if not self.controller.clarification_ready(ticket):
                        return 'cancelled'
                    next_ticket = self.controller.snapshot().ticket
                    if next_ticket.generation != ticket.generation + 1:
                        return 'cancelled'
                    ticket = next_ticket
                    if ticket.phase != Phase.SPEAKING:
                        return 'clarification_text_only'
                    sound = self.synthesize(CLARIFICATION)
                    if self.controller.snapshot().ticket != ticket:
                        return 'cancelled'
                    self.playback(sound)
                    return 'clarification_played' if self.controller.playback_done(ticket) else 'cancelled'
            if not self.controller.transcription_done(ticket, text):
                return 'cancelled'
            next_ticket = self.controller.snapshot().ticket
            if next_ticket.generation != ticket.generation + 1:
                return 'cancelled'
            ticket = next_ticket
            if not text.strip():
                return 'empty'
            if ticket.phase != Phase.THINKING:
                return 'cancelled'
            answer = self.chat(text)
            if not self.controller.chat_done(ticket, answer):
                return 'cancelled'
            next_ticket = self.controller.snapshot().ticket
            if next_ticket.generation != ticket.generation + 1:
                return 'cancelled'
            ticket = next_ticket
            if ticket.phase != Phase.SPEAKING:
                return 'text_only'
            sound = self.synthesize(answer)
            if self.controller.snapshot().ticket != ticket:
                return 'cancelled'
            self.playback(sound)
            return 'played' if self.controller.playback_done(ticket) else 'cancelled'
        except Exception:
            self.controller.fail(ticket)
            return 'failed'
        finally:
            self._busy.release()
