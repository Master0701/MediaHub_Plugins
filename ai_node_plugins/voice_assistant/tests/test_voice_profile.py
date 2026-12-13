import dataclasses, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from mediahub_voice_core.voice_profile import VoiceProfile,encode_profile,decode_profile,load_profile,save_profile
from mediahub_voice_core.capture import CaptureSettings
from mediahub_voice_core.piper_tts import TtsSettings

class Tests(unittest.TestCase):
    def test_defaults(self):
        p=VoiceProfile(); self.assertFalse(p.enabled); self.assertTrue(p.manual_allowed and p.wake_allowed and p.tts_enabled)
        self.assertEqual((p.speech_model,p.chat_context,p.speech_idle_seconds,p.chat_idle_seconds,p.piper_backend),('medium',4096,300,300,'cpu'))
        self.assertEqual((p.tts.speed,p.tts.volume,p.tts.noise_factor,p.tts.rhythm_factor),(.9,.9,.5,.5))
        self.assertEqual(p.capture,CaptureSettings())
    def test_disabled_no_activation(self):
        for mode in ('manual','wake','unknown'):
            with self.assertRaises(ValueError): VoiceProfile().activation_settings(mode)
    def test_activation_modes(self):
        p=VoiceProfile(enabled=True,wake_word='Hey Test',wake_threshold=.6,tts_enabled=False)
        m=p.activation_settings('manual'); w=p.activation_settings('wake')
        self.assertTrue(m.manual and not m.wake_word_enabled); self.assertTrue(w.wake_word_enabled and not w.manual)
        self.assertFalse(w.tts_enabled); self.assertEqual((w.wake_word,w.wake_threshold),('Hey Test',.6))
    def test_disallowed_mode(self):
        p=VoiceProfile(enabled=True,wake_allowed=False)
        with self.assertRaises(ValueError): p.activation_settings('wake')
        with self.assertRaises(ValueError): VoiceProfile(enabled=True,wake_allowed=False,manual_allowed=False)
    def test_microphone(self):
        p=VoiceProfile(microphone_name='ASUS'); self.assertEqual(p.resolve_microphone([{'id':7,'name':'ASUS'}]),7)
        self.assertEqual(VoiceProfile().resolve_microphone([]),-1)
    def test_missing_ambiguous_microphone(self):
        p=VoiceProfile(microphone_name='ASUS')
        for d in ([],[{'id':1,'name':'ASUS'},{'id':2,'name':'ASUS'}]):
            with self.assertRaises(ValueError): p.resolve_microphone(d)
    def test_provider_preferences_not_applied(self):
        p=VoiceProfile(speech_backend='cpu',chat_context=8192)
        self.assertEqual(p.provider_preferences()['speech_backend'],'cpu'); self.assertEqual(p.provider_preferences()['chat_context'],8192)
        self.assertEqual(p.dialog_preferences(),{'speech_model':'medium','speech_idle_seconds':300,'chat_idle_seconds':300})
    def test_ranges(self):
        for kw in ({'speech_idle_seconds':9},{'chat_idle_seconds':3601},{'chat_context':1234},{'speech_model':'bogus'}, {'piper_backend':'invalid'},{'wake_threshold':float('nan')},{'enabled':1},{'wake_word':'\nHey'}):
            with self.subTest(kw=kw),self.assertRaises((ValueError,TypeError)): VoiceProfile(**kw)
    def test_roundtrip(self):
        p=VoiceProfile(enabled=True,microphone_name='Mikrofon Ä',chat_context=8192,tts=TtsSettings(voice_id='jarvis-medium',speed=1.1),capture=CaptureSettings(silence_frames=17))
        self.assertEqual(decode_profile(encode_profile(p)),p)
    def test_unknown_version(self):
        d=json.loads(encode_profile(VoiceProfile())); d['version']=2
        with self.assertRaises(ValueError): decode_profile(json.dumps(d).encode())
    def test_unknown_missing_fields(self):
        for add in (True,False):
            d=json.loads(encode_profile(VoiceProfile()))
            if add: d['profile']['runtime_path']='untrusted'
            else: del d['profile']['wake_word']
            with self.assertRaises(ValueError): decode_profile(json.dumps(d).encode())
    def test_nested_fields(self):
        d=json.loads(encode_profile(VoiceProfile())); d['profile']['tts']['unexpected']=1
        with self.assertRaises(ValueError): decode_profile(json.dumps(d).encode())
    def test_duplicate_and_nonfinite(self):
        for data in (b'{"version":1,"version":1,"profile":{}}',b'{"version":NaN,"profile":{}}'):
            with self.assertRaises(ValueError): decode_profile(data)
    def test_missing_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'profile.json'; self.assertFalse(load_profile(f).enabled); self.assertFalse(f.exists())
            f.write_bytes(b'broken'); self.assertRaises(ValueError,load_profile,f); self.assertEqual(f.read_bytes(),b'broken')
    def test_save_reload_no_backup(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'profile.json'; save_profile(f,VoiceProfile()); p=VoiceProfile(enabled=True,chat_idle_seconds=500); save_profile(f,p)
            self.assertEqual(load_profile(f),p); self.assertEqual(list(Path(d).iterdir()),[f])
    def test_failed_replace_preserves_original(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'profile.json'; save_profile(f,VoiceProfile()); before=f.read_bytes()
            with patch('mediahub_voice_core.voice_profile.os.replace',side_effect=OSError('test')):
                with self.assertRaises(OSError): save_profile(f,VoiceProfile(enabled=True))
            self.assertEqual(f.read_bytes(),before); self.assertEqual(list(Path(d).iterdir()),[f])
    def test_size_bound(self):
        with self.assertRaises(ValueError): decode_profile(b' '*16385)
