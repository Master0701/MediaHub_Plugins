"""VA-005b DEV provider boundary. No registration, network or implicit installation."""
from dataclasses import dataclass
from .dialog import Dialog
from .piper_tts import PcmAudio, TtsSettings, checked_text


class ProviderUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Provider:
    ready: object
    invoke: object

    def call(self, *args):
        if self.ready() is not True:
            raise ProviderUnavailable('provider_not_ready')
        return self.invoke(*args)


class VoiceProviders:
    """Trusted adapters must use Node admission, deadlines and lifecycle themselves.

    CUDA admission is a context manager yielding True only while a reservation
    is held. No fallback after an admitted provider starts or raises an error.
    """
    def __init__(self, *, speech, chat, cpu, cuda, cuda_admission, playback,
                 settings=None, backend='auto', cpu_fallback=True):
        if backend not in ('auto', 'cpu', 'cuda') or type(cpu_fallback) is not bool:
            raise ValueError('invalid_backend_policy')
        self.speech, self.chat = speech, chat
        self.cpu, self.cuda = cpu, cuda
        self.cuda_admission, self.playback = cuda_admission, playback
        self.settings = settings if settings is not None else TtsSettings()
        if not isinstance(self.settings, TtsSettings):
            raise TypeError('invalid_tts_settings')
        self.backend, self.cpu_fallback = backend, cpu_fallback

    def transcribe(self, audio):
        text = self.speech.call(audio)
        if not isinstance(text, str):
            raise ValueError('invalid_transcript')
        return text

    def answer(self, text):
        return checked_text(self.chat.call(text))

    def synthesize(self, text):
        text = checked_text(text)
        if self.backend != 'cpu' and self.cuda.ready() is True:
            with self.cuda_admission() as granted:
                if granted is True:
                    return self._audio(self.cuda.call(text, self.settings))
        if self.backend != 'cpu' and not self.cpu_fallback:
            raise ProviderUnavailable('cuda_not_admitted')
        return self._audio(self.cpu.call(text, self.settings))

    @staticmethod
    def _audio(audio):
        if not isinstance(audio, PcmAudio):
            raise ValueError('invalid_provider_audio')
        return audio

    def play(self, audio):
        self.playback.call(self._audio(audio))

    def dialog(self, controller):
        return Dialog(controller, transcribe=self.transcribe, chat=self.answer,
                      synthesize=self.synthesize, playback=self.play)


def windows_playback(audio):
    """Explicit synchronous local output; never called automatically at import."""
    import winsound
    winsound.PlaySound(VoiceProviders._audio(audio).wav_bytes(),
                       winsound.SND_MEMORY | winsound.SND_NODEFAULT)
