"""One submitted audio utterance or text; no microphone, playback or tool execution."""
import base64
import math
import struct
import tempfile
from pathlib import Path
from contextlib import nullcontext
from .piper_tts import PcmAudio, checked_text

MAX_WAV = 44 + 2 * 48000 * 30
SPEECH_MODELS = frozenset(("tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"))


# Local-only conservative heuristic, not a calibrated probability. Some speech
# backends omit segment confidence fields; do not pretend they are available.
def transcription_quality(transcription):
    segments = transcription.get('segments')
    if not isinstance(segments, list):
        return {'state':'unavailable','segments':0,'scored':0}
    active = [x for x in segments if isinstance(x,dict) and isinstance(x.get('text'),str) and x['text'].strip()]
    def number(value, lower=None, upper=None):
        if type(value) not in (int, float):
            return None
        try:
            value = float(value)
        except (OverflowError, ValueError):
            return None
        if not math.isfinite(value) or (lower is not None and value < lower) or (upper is not None and value > upper):
            return None
        return value

    scores, silence, ratios, words, flags = [], [], [], [], []
    uncertain_words = 0
    for seg in active:
        score = number(seg.get('avg_logprob'), upper=0)
        ns = number(seg.get('no_speech_prob'), 0, 1)
        ratio = number(seg.get('compression_ratio'), 0)
        if score is not None: scores.append(score)
        if ns is not None: silence.append(ns)
        if ratio is not None: ratios.append(ratio)
        # Only strong combined evidence (or uniformly low segment scores)
        # triggers a clarification. One uncertain word is not enough.
        flags.append(score is not None and (score < -1.0 or (
            score < -0.7 and ((ns is not None and ns > 0.6) or
                              (ratio is not None and ratio > 2.4)))))
        entries = seg.get('words')
        if isinstance(entries, list):
            for word in entries:
                if isinstance(word, dict) and isinstance(word.get('word'), str) and word['word'].strip():
                    value = number(word.get('probability'), 0, 1)
                    if value is not None:
                        words.append(value)
                        uncertain_words += int(value < 0.5)
    state = 'unavailable' if not active or len(scores) != len(active) else ('low' if all(flags) else 'not_flagged')
    return {'state': state, 'segments': len(active), 'scored': len(scores),
            'avg_logprob_min': min(scores) if scores else None,
            'avg_logprob_max': max(scores) if scores else None,
            'no_speech_scored': len(silence), 'no_speech_prob_max': max(silence) if silence else None,
            'compression_scored': len(ratios), 'compression_ratio_max': max(ratios) if ratios else None,
            'words_scored': len(words), 'word_probability_min': min(words) if words else None,
            'words_below_0_5': uncertain_words}

LOCAL_VOICE_SYSTEM = (
    'Du bist der lokale MediaHub-KI-Assistent. MediaHub ist ein selbst entwickeltes Medienverwaltungsprogramm. '
    'Antworte standardmaessig auf Deutsch, freundlich, klar, knapp und direkt. Erfinde keine Informationen. '
    'Die Benutzereingabe stammt aus automatischer Spracherkennung und kann Fehler enthalten. '
    'Bei einer klaren Frage antworte direkt. Wenn die Aussage unklar, widerspruechlich oder sprachlich entstellt ist '
    'und mehrere Bedeutungen moeglich sind, frage kurz nach oder bitte um Wiederholung. '
    'Erfinde keine Rechenaufgabe, keine fehlenden Woerter und keine Absicht. '
    'Bei eindeutigem Sinn trotz kleiner Grammatikfehler antworte normal. '
    'Wenn du etwas nicht weisst, sage es.'
    ' Beachte den gesamten bisherigen Dialog, nicht nur den letzten Satz. Bei einer Folgefrage bestimme zuerst, worauf das, diese, davon, es oder eine ausgelassene Angabe im bisherigen Gespräch verweist. Beziehe die Antwort auf genau diese Sache und die erfragte Einheit. Bei einer Umrechnung oder Mengenfrage prüfe die Rechnung und Einheit vor der kurzen Antwort. Wenn der Bezug aus dem Verlauf eindeutig ist, frage nicht unnötig nach; wenn er nicht eindeutig ist, frage gezielt nach. Antworte auf Deutsch.'
)

# Conservative byte budget, not a tokenizer measurement. Keep the original
# DB untouched, and omit older messages rather than rewriting their contents.
HISTORY_MESSAGES = 12
HISTORY_BYTES = 2000

def history_window(messages, budget=HISTORY_BYTES):
    if not isinstance(messages, list): raise ValueError('invalid_voice_history')
    selected=[]; used=0
    for item in reversed(messages[-HISTORY_MESSAGES:]):
        if (not isinstance(item,dict) or set(item)!={'role','content'} or
                item['role'] not in ('user','assistant') or not isinstance(item['content'],str)
                or not item['content'].strip()):
            raise ValueError('invalid_voice_history')
        size=len(item['content'].encode('utf-8'))
        if used+size>budget: break
        selected.append(dict(item)); used+=size
    return list(reversed(selected))

def validate_history(messages):
    if not isinstance(messages,list) or len(messages)>HISTORY_MESSAGES:
        raise ValueError('invalid_voice_history')
    if history_window(messages)!=messages:
        raise ValueError('invalid_voice_history')
    return [dict(m) for m in messages]

def decode_audio(value):
    if not isinstance(value, str) or len(value) > 4 * ((MAX_WAV + 2)//3):
        raise ValueError('invalid_audio_size')
    try:
        raw = base64.b64decode(value, validate=True)
        rate = struct.unpack_from('<I', raw, 24)[0]
        audio = PcmAudio(rate, raw[44:])
        if len(raw) > MAX_WAV or audio.seconds > 30 or audio.wav_bytes() != raw:
            raise ValueError('invalid_pcm_wav')
    except Exception:
        raise ValueError('invalid_pcm_wav') from None
    return raw


class NodeDialog:
    def __init__(self, workers, manager, piper):
        self.workers, self.manager, self.piper = workers, manager, piper
        self.speech_model = "medium"
        self.speech_idle_seconds = 300
        self.chat_idle_seconds = 300
        self.local_profile = None

    def worker(self, plugin, job):
        # Match the actual selected executable, not just a public status record.
        worker = self.workers.find_for_job(job)
        if (worker is None or worker.get('worker_id') != plugin + '.worker'
                or worker.get('metadata', {}).get('plugin_id') != plugin):
            raise RuntimeError('dialog_provider_unavailable')
        engine = worker['metadata'].get('engine')
        if isinstance(engine, dict) and engine.get('available') is False:
            raise RuntimeError('dialog_provider_unavailable')
        return worker

    def invoke(self, plugin, job, payload, job_id, execution, *, local_idle_seconds=None, local_voice_profile=None):
        worker = self.worker(plugin, job)
        budget = worker['metadata'].get('gpu_reservation')
        lease = nullcontext()
        if budget is not None:
            if self.manager is None:
                raise RuntimeError('dialog_resource_manager_unavailable')
            lease = self.manager.reserve(job_id + ':' + job, budget['device_id'], budget['mib'])
        # The outer dispatched job holds lifecycle protection for all stages.
        with lease:
            try:
                request = {'job_id': job_id, 'job_type': job, 'payload': payload, 'execution': execution}
                policy = {} if local_idle_seconds is None else {'local_idle_seconds': local_idle_seconds}
                if local_voice_profile is not None:
                    policy['local_voice_profile'] = local_voice_profile
                result = worker['handler'](request, **policy)
            except Exception:
                raise RuntimeError('dialog_provider_failed:' + job) from None
        if not isinstance(result, dict) or result.get('status') != 'completed':
            raise RuntimeError('dialog_provider_failed:' + job)
        return result

    def transcribe(self, audio, job_id, *, local=False):
        worker = self.worker('mediahub.speech_to_text', 'speech_to_text')
        profile = self.local_profile if local else None
        execution = {'backend':'auto'}
        options = {'language':'de', 'reuse_model':True, 'model':self.speech_model}
        if local:
            options['quality_evidence'] = True
        if profile is not None:
            # Explicit profile only: mode, not the ignored backend key.
            selected = worker['handler'].voice_profile_check(profile.speech_backend)
            execution = {'mode': 'gpu' if selected['backend']=='cuda' else 'cpu'}
            options.update(model=profile.speech_model, local_files_only=True)
        with tempfile.TemporaryDirectory(prefix='mh_voice_') as folder:
            path = Path(folder) / 'utterance.wav'
            path.write_bytes(audio)
            result = self.invoke('mediahub.speech_to_text', 'speech_to_text',
                {'input':str(path), 'options':options}, job_id, execution,
                local_idle_seconds=(profile.speech_idle_seconds if profile is not None else self.speech_idle_seconds) if local else None)
        trans = result.get('transcription')
        if not isinstance(trans, dict) or not isinstance(trans.get('text'),str):
            raise RuntimeError('dialog_invalid_transcription')
        if local and transcription_quality(trans)['state']=='low':
            return ''  # existing dialog clarification path; no chat call
        return trans['text']

    def answer(self, text, job_id, *, local=False, history=None):
        text = checked_text(text)
        payload={'prompt':text,'max_tokens':256}
        if history is not None and not local:
            raise ValueError('voice_history_requires_local')
        if local:
            context=[] if history is None else validate_history(history)
            # Leave more room for unusually long or multibyte current input.
            budget=max(0,HISTORY_BYTES-max(0,len(text.encode('utf-8'))-1000))
            context=history_window(context,budget)
            payload={'messages':[{'role':'system','content':LOCAL_VOICE_SYSTEM},*context,{'role':'user','content':text}], 'max_tokens':256,'temperature':0.2}
        profile = self.local_profile if local else None
        answer = self.invoke('mediahub.interaktions_ki','chat',payload, job_id, {},
            local_idle_seconds=(profile.chat_idle_seconds if profile is not None else self.chat_idle_seconds) if local else None,
            local_voice_profile=(profile.chat_backend, profile.chat_context) if profile is not None else None)
        if answer.get('tool_calls') or not isinstance(answer.get('text'),str) or not answer['text'].strip():
            raise RuntimeError('dialog_invalid_answer')
        output = answer['text']
        if len(output) > 16000:
            raise RuntimeError('dialog_answer_too_long')
        return output

    def run(self, payload, job_id):
        if (not isinstance(payload, dict) or set(payload) - {'text','audio_wav_b64','tts'}
                or ('text' in payload) == ('audio_wav_b64' in payload)
                or type(payload.get('tts', False)) is not bool):
            raise ValueError('invalid_dialog_payload')
        tts = payload.get('tts', False)
        if tts and (self.piper is None or self.piper.spec is None or self.piper.failed):
            raise RuntimeError('dialog_tts_not_configured')
        self.worker('mediahub.interaktions_ki', 'chat')
        if 'text' in payload:
            text = checked_text(payload['text'])
        else:
            audio = decode_audio(payload['audio_wav_b64'])
            self.worker('mediahub.speech_to_text', 'speech_to_text')
            trans = {'text': self.transcribe(audio, job_id)}
            if not trans['text'].strip():
                return {'status':'completed','text':'','answer':'','audio_wav_b64':None,'played':False}
            text = checked_text(trans['text'])
        output = self.answer(text, job_id)
        sound = None
        if tts:
            pcm = self.piper.synthesize(checked_text(output))
            if not isinstance(pcm, PcmAudio):
                raise RuntimeError('dialog_invalid_audio')
            sound = base64.b64encode(pcm.wav_bytes()).decode('ascii')
        return {'status':'completed','text':text,'answer':output,'audio_wav_b64':sound,'played':False}
