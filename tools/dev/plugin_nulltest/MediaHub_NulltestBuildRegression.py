"""Check embedded DEV package builder with temporary fixture repositories only."""
import base64,gzip,json,re,shutil,sys,tempfile,types,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
repo=Path(sys.argv.pop(1)).resolve(strict=True)
folder=repo/'tools/dev/plugin_nulltest'
# Historical DEV builder fixture, retained byte-for-byte; not a launchable nulltest.
encoded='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'
helper=types.ModuleType('nulltest_build_helper')
exec(compile(gzip.decompress(base64.b64decode(encoded)),'<embedded helper>','exec'),helper.__dict__)
class FreshBuildTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='mh_build_regression_');self.addCleanup(temp.cleanup)
        root=Path(temp.name);self.plugins=root/'pluginsrepo';self.node=root/'noderepo';self.output=root/'test_output'
        self.plugins.mkdir();self.node.mkdir();shutil.copyfile(repo/'build_plugins.py',self.plugins/'build_plugins.py')
        self.names={'python_runtime':'PythonRuntime','gliner':'GLiNER','smolvlm2':'SmolVLM2Vision','speech_to_text':'Speech-to-Text','interaktions_ki':'Interaktions-KI'}
        for key,name in self.names.items():
            source=self.plugins/'ai_node_plugins'/key;source.mkdir(parents=True)
            deps=[] if key in ('python_runtime','interaktions_ki') else [{'id':'mediahub.python_runtime','minimum_version':'0.1.0','targets':['windows_compute']}]
            meta=dict(id='mediahub.'+key,name=name,version='0.9.9',type='worker',entrypoint='plugin:Plugin',api_version=1,targets=['windows_compute'],dependencies=deps)
            (source/'plugin.json').write_text(json.dumps(meta),encoding='utf-8')
            for filename in ('README.md','CHANGELOG.md','requirements.txt','plugin.py'):(source/filename).write_text('fixture\n',encoding='utf-8')
            (source/'web').mkdir();(source/'web/index.html').write_text('fixture html',encoding='utf-8')
            (source/'__pycache__').mkdir();(source/'__pycache__/x.pyc').write_bytes(b'ignored')
            if key=='smolvlm2':
                # Placeholder binaries only in the fixture; no real FFmpeg download.
                tools=source/'tools/ffmpeg';tools.mkdir(parents=True)
                (tools/'ffmpeg.exe').write_bytes(b'fixture');(tools/'ffprobe.exe').write_bytes(b'fixture')
        for name in ('release','catalog'):
            (self.plugins/name).mkdir();(self.plugins/name/'untouched.txt').write_text('original',encoding='utf-8')
    def run_build(self,keys,output=None):return helper.build(self.plugins,output or self.output,keys,self.node)
    def test_all_profiles_fresh(self):
        result=self.run_build(['gliner','smolvlm2','speech_to_text','interaktions_ki'])
        self.assertEqual([x['plugin'] for x in result],list(self.names))
        for item in result:
            package=self.output/item['package'];self.assertEqual(helper.sha(package),item['sha256'])
            self.assertTrue(package.with_suffix('.mhaiplugin.sha256').is_file())
            with zipfile.ZipFile(package) as archive:
                self.assertIn('mediahub.'+item['plugin']+'/web/index.html',archive.namelist());self.assertFalse(any('__pycache__' in name for name in archive.namelist()))
        self.assertEqual(json.loads((self.output/'DEV_build_manifest.json').read_text()),result)
        for name in ('release','catalog'):
            self.assertEqual([p.name for p in (self.plugins/name).iterdir()],['untouched.txt']);self.assertEqual((self.plugins/name/'untouched.txt').read_text(),'original')
    def test_selection_and_dependency(self):
        self.assertEqual([x['plugin'] for x in self.run_build(['speech_to_text','speech_to_text'])],['python_runtime','speech_to_text'])
    def test_existing_output_refused(self):
        self.output.mkdir();marker=self.output/'old';marker.write_bytes(b'keep')
        with self.assertRaises(ValueError):self.run_build(['gliner'])
        self.assertEqual(marker.read_bytes(),b'keep')
    def test_protected_repositories_refused(self):
        for target in (self.plugins/'release/new',self.node/'dist/new'):
            with self.assertRaises(ValueError):self.run_build(['gliner'],target)
            self.assertFalse(target.exists())
    def test_missing_source_refused(self):
        with self.assertRaises(ValueError):self.run_build(['not_installed'])
        self.assertFalse(self.output.exists())
    def test_unhandled_dependency_refused(self):
        source=self.plugins/'ai_node_plugins/gliner/plugin.json';meta=json.loads(source.read_text());meta['dependencies'].append({'id':'mediahub.other'});source.write_text(json.dumps(meta))
        with self.assertRaises(ValueError):self.run_build(['gliner'])
        self.assertFalse(self.output.exists())
    def test_source_change_detected(self):
        builder=helper.load_builder(self.plugins);original=builder.build_ai_node_plugin
        def modified(key,source):
            package=original(key,source);(source/'plugin.py').write_text('changed');return package
        with patch.object(builder,'build_ai_node_plugin',modified),patch.object(helper,'load_builder',return_value=builder):
            with self.assertRaises(ValueError):self.run_build(['gliner'])
        self.assertFalse((self.output/'DEV_build_manifest.json').exists())
if __name__=='__main__':unittest.main(verbosity=2)
