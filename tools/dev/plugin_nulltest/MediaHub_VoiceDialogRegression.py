"""Pure adapter regressions; no network, microphone, GPU or installation."""
import base64,gzip,json,re,sys,unittest
from pathlib import Path
folder=Path(sys.argv.pop(1)).resolve()
sys.path.insert(0,str(folder))
import MediaHub_VoiceDialogNulltest as d
import MediaHub_VoiceDialogChild as c

class Regression(unittest.TestCase):
    def test_child_from_original(self):
        s=(folder/'MediaHub_Gemeinsamer_Nulltest_v1.0.29.ps1').read_text(encoding='utf-8-sig')
        enc,=re.findall(r"Write-Embedded \(Join-Path \$internal 'Interaktions_KI_CPU_CUDA.ps1'\) '([^']+)'",s)
        old=gzip.decompress(base64.b64decode(enc)).decode('utf-8-sig')
        child=c.derive(old)
        self.assertIn("'X-Speech-Install-Profile'='cpu'",child)
        self.assertIn('ECHTES NATIVES TOOL-CALLING BESTANDEN',child)
        self.assertIn('Stop-OwnNode',child)
        self.assertIn('ECHTER PRIVATER CPU-SPRACHDIALOG BESTANDEN',child)
        self.assertNotIn("& (Join-Path $PSScriptRoot 'Speech_Llama_Joint_GPU.ps1')",child)
    def test_changed_child_refused(self):
        with self.assertRaises(ValueError):c.derive('modified')
    def test_question(self):
        self.assertTrue(d.matches_question('Wie viel ist drei plus 3?',3))
        self.assertTrue(d.matches_question('2+2',2))
        self.assertFalse(d.matches_question('drei plus zwei',3))
    def test_answer(self):
        self.assertTrue(d.matches_number('Vier.',4));self.assertFalse(d.matches_number('vierzig',4))
        self.assertTrue(d.matches_number('6',6));self.assertFalse(d.matches_number('16',6))
    def test_stt(self):
        self.assertEqual(d.speech_result({'transcription':{'engine':'faster_whisper','text':'Beispiel','execution':{'backend':'cpu'}}}),'Beispiel')
    def test_stt_wrong_backend(self):
        with self.assertRaises(ValueError):d.speech_result({'transcription':{'engine':'faster_whisper','text':'Beispiel','execution':{'backend':'cuda'}}})
    def test_chat(self):
        self.assertEqual(d.chat_result({'backend_verified':True,'backend_used':'cpu','text':'Vier.'}),'Vier.')
    def test_chat_unverified(self):
        with self.assertRaises(ValueError):d.chat_result({'backend_verified':False,'backend_used':'cpu','text':'Vier.'})
    def test_chat_tools_refused(self):
        with self.assertRaises(ValueError):d.chat_result({'backend_verified':True,'backend_used':'cpu','text':'Vier.','tool_calls':[{}]})
    def test_job(self):
        calls=[]
        def call(path,method='GET',payload=None):
            calls.append((path,method,payload));return {'job_id':'abc'} if path=='/jobs' else {'status':'completed','result':{'output':{'ok':True}}}
        out,ev=d.job('chat',{'prompt':'Test'},call)
        self.assertEqual(out,{'ok':True});self.assertEqual(ev['job_id'],'abc');self.assertEqual(calls[0][2]['execution'],{'mode':'cpu'})
    def test_job_incomplete(self):
        def call(path,method='GET',payload=None):return {'id':'abc'} if path=='/jobs' else {'status':'failed'}
        with self.assertRaises(ValueError):d.job('chat',{},call)
    def test_job_id_injection(self):
        with self.assertRaises(ValueError):d.job('chat',{},lambda *a:{'job_id':'../other'})

if __name__=='__main__':unittest.main(verbosity=2)
