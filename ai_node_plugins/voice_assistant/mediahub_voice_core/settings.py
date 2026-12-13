"""Pure configuration contract; no device access or provider installation."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class VoiceSettings:
    manual: bool = False
    wake_word_enabled: bool = False
    tts_enabled: bool = False
    wake_word: str = "Hey Jarvis"
    language: str = "de"
    wake_threshold: float = 0.5

    def __post_init__(self):
        for name in ("manual", "wake_word_enabled", "tts_enabled"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be bool")
        if (type(self.wake_threshold) not in (int, float)
                or not math.isfinite(self.wake_threshold)
                or not 0.05 <= self.wake_threshold <= 0.99):
            raise ValueError("Invalid wake_threshold")
        for name, limit in (("wake_word", 64), ("language", 16)):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f"Invalid {name}")


@dataclass(frozen=True)
class ProviderAvailability:
    capture: bool = False
    speech_to_text: bool = False
    chat: bool = False
    wake_word: bool = False
    text_to_speech: bool = False

    def __post_init__(self):
        if any(type(value) is not bool for value in vars(self).values()):
            raise TypeError("Availability must be boolean")

    def missing(self, settings: VoiceSettings, *, wake_session: bool = False) -> tuple[str, ...]:
        if not (settings.manual or settings.wake_word_enabled):
            return ()
        required = ["capture", "speech_to_text", "chat"]
        if settings.wake_word_enabled and not (settings.manual or wake_session):
            required.append("wake_word")
        if settings.tts_enabled:
            required.append("text_to_speech")
        return tuple(name for name in required if not getattr(self, name))
