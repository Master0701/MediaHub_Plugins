"""Local approved llama context profile, no real process or GPU."""
import sys, tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'interaktions_ki'))
import auto_server as a

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.config=self.root/'plugin_runtimes/interaktions_ki/launch_config.json'
        self.config.parent.mkdir(parents=True)
        self.endpoint='http://127.0.0.1:8765/v1'
        self.uuid='GPU-60ad526d-9a75-2945-38e1-60c314a92786'
    def set_config(self, **kw):
        self.config.write_text(json.dumps({'schema':1,'approved':True,'profile':'cuda',**kw}),encoding='utf-8')
    def test_default(self):
        self.assertEqual(a.configured_context_tokens(self.root),16384)
        self.set_config(); self.assertEqual(a.configured_context_tokens(self.root),16384)
    def test_opt_in_and_validation(self):
        for n in (4096,8192,16384):
            self.set_config(context_tokens=n); self.assertEqual(a.configured_context_tokens(self.root),n)
        for n in (True,'4096',0,32768,4096.0,None):
            self.set_config(context_tokens=n)
            with self.assertRaises(ValueError): a.configured_context_tokens(self.root)
        self.set_config(context_tokens=4096,approved=False)
        with self.assertRaises(ValueError): a.configured_context_tokens(self.root)
    def test_actual_launch_arguments_and_warm_change(self):
        process=Mock(); process.poll.return_value=None
        with patch.multiple(a,_owned_process=None,_owned_mode=None,_owned_log=None,_owned_port=None,_owned_gpu_uuid=None,_owned_context_tokens=None,_managed_manager=None),patch.object(a,'server_health',return_value={'reachable':False}) as health,patch.object(a,'plan_launch',return_value={'command':['llama-server']}),patch.object(a,'launch_foreground',return_value={'process':process}) as launch:
            self.set_config(context_tokens=4096)
            a.ensure_running(self.endpoint,self.root,gpu_uuid=self.uuid)
            command=launch.call_args.args[0]['command']; self.assertEqual(command[command.index('--ctx-size')+1],'4096')
            health.return_value={'reachable':True}; a.ensure_running(self.endpoint,self.root,gpu_uuid=self.uuid)
            self.set_config(context_tokens=16384)
            with self.assertRaisesRegex(RuntimeError,'context changed'): a.ensure_running(self.endpoint,self.root,gpu_uuid=self.uuid)
            launch.assert_called_once()
if __name__=='__main__': unittest.main()
