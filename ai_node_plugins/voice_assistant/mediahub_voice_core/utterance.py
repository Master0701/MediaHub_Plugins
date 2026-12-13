"""Local transcript policy. Never authorizes a wake activation on its own."""
import re
from dataclasses import dataclass

CLARIFICATION = 'Entschuldigung, das habe ich nicht richtig verstanden. Kannst du die Frage wiederholen?'
SEP = r'[\s,.:;!?\-\u2013\u2014]'

def _pattern(phrase):
    words=phrase.split()
    return re.compile(r'^\s*["\u201e\u201c\u201d]*'+(SEP+'+').join(re.escape(w) for w in words)+r'(?=$|'+SEP+r')'+SEP+'*',re.IGNORECASE)

def _distance(a, b):
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(row[j]+1, nxt[-1]+1, row[j-1]+(x != y)))
        row = nxt
    return row[-1]

# Only the already confirmed stock wake path can use a fuzzy prefix.
# Require an exact greeting, a short alphabetic name and a bounded edit
# distance. Two edits additionally require the distinctive final 'vis'.
_STOCK_PREFIX = re.compile(r'^\s*["\u201e\u201c\u201d]*hey'+SEP+r'+([a-zA-Z]{5,7})(?=$|'+SEP+r')'+SEP+r'*', re.IGNORECASE)

@dataclass(frozen=True)
class TranscriptPolicy:
    phrase: str = 'Hey Jarvis'
    wake_confirmed: bool = False
    def __post_init__(self):
        if not isinstance(self.phrase,str) or not self.phrase.strip() or len(self.phrase)>64: raise ValueError('invalid phrase')
        if type(self.wake_confirmed) is not bool: raise TypeError('wake_confirmed must be bool')
    def __call__(self,text):
        if not isinstance(text,str): raise TypeError('transcript must be str')
        text=text.strip()
        if not text: return None
        match = _pattern(self.phrase).match(text)
        if match:
            remainder=text[match.end():].strip()
            return remainder if any(c.isalnum() for c in remainder) else None
        if self.wake_confirmed and self.phrase.strip().casefold()=='hey jarvis':
            match = _STOCK_PREFIX.match(text)
            if match:
                name=match.group(1).casefold()
                distance=_distance(name,'jarvis')
                if distance <= 1 or (distance == 2 and name.endswith('vis')):
                    remainder=text[match.end():].strip()
                    return remainder if any(c.isalnum() for c in remainder) else None
        if self.wake_confirmed: return None
        return text if any(c.isalnum() for c in text) else None
