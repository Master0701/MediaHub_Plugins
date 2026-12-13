"""VA-007b: real package builder and dependency inspection in temporary directories only."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

NODE = Path(sys.argv.pop(1)).resolve(strict=True)
REPO = Path(sys.argv.pop(1)).resolve(strict=True)
VOICE = REPO / 'ai_node_plugins/voice_assistant'
sys.path.insert(0, str(NODE))
from windows_compute_node.plugins.installer import ComputePluginInstaller, PluginInstallError
if '--build-candidate' not in sys.argv:
    from windows_compute_node.plugins.dependency_plan import resolve

CORE = ['mediahub_voice_core/__init__.py', 'mediahub_voice_core/capture.py', 'mediahub_voice_core/dialog.py', 'mediahub_voice_core/local_service.py', 'mediahub_voice_core/local_session.py', 'mediahub_voice_core/node_dialog.py', 'mediahub_voice_core/node_resources.py', 'mediahub_voice_core/piper_cuda_runner.py', 'mediahub_voice_core/piper_lifecycle.py', 'mediahub_voice_core/piper_node_cuda.py', 'mediahub_voice_core/piper_resident.py', 'mediahub_voice_core/piper_runtime.py', 'mediahub_voice_core/piper_runtime_runner.py', 'mediahub_voice_core/piper_tts.py', 'mediahub_voice_core/providers.py', 'mediahub_voice_core/provisioning.py', 'mediahub_voice_core/reviewed_assets.py', 'mediahub_voice_core/settings.py', 'mediahub_voice_core/utterance.py', 'mediahub_voice_core/voice_control.py', 'mediahub_voice_core/voice_profile.py', 'mediahub_voice_core/wake_runtime.py', 'mediahub_voice_core/wake_runtime_runner.py', 'mediahub_voice_core/wake_word.py', 'mediahub_voice_core/windows_capture.py']
DOCS = ['README.md','CHANGELOG.md','LICENSE','THIRD_PARTY_LICENSES.md','requirements.txt','requirements-piper.dev.txt','requirements-wake-word.dev.txt','requirements-piper-cuda.dev.lock']
EXPECTED = {'mediahub.python_runtime':'0.1.3','mediahub.speech_to_text':'0.1.3','mediahub.interaktions_ki':'0.1.15'}

def read_plain(root, name):
    path = root
    for part in name.split('/'):
        path = path / part
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
            raise ValueError('reparse point: '+str(path))
    if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('not a small source file: '+str(path))
    return path.read_bytes()

def stage_source(dst):
    dst.mkdir(parents=True, exist_ok=False)
    actual = sorted('mediahub_voice_core/'+f.name for f in (VOICE/'mediahub_voice_core').glob('*.py'))
    if actual != CORE:
        raise ValueError('Voice core inventory changed; review package allowlist')
    for name in ['plugin.py', *CORE, *DOCS]:
        target = dst/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(read_plain(VOICE,name))
    (dst/'plugin.json').write_bytes(read_plain(VOICE,'plugin.package.dev.json'))

class VoicePackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='mh_voice_package_')
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        spec=importlib.util.spec_from_file_location('va007b_real_builder',REPO/'build_plugins.py')
        cls.builder=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.builder)
        cls.builder.RELEASE_DIR=cls.root/'packages'
        cls.source=cls.root/'stage'/'voice_assistant'
        stage_source(cls.source)
        cls.meta=json.loads((cls.source/'plugin.json').read_text(encoding='utf-8'))
        # No network permitted; use the existing build function, not a second packager.
        with patch.object(cls.builder.urllib.request,'urlopen',side_effect=AssertionError('network forbidden')):
            cls.pkg=cls.builder.build_ai_node_plugin('voice_assistant',cls.source)
        cls.installer=ComputePluginInstaller(plugin_root=cls.root/'inspection_only')
        cls.package_hash=hashlib.sha256(cls.pkg.read_bytes()).hexdigest()
        print('VA007b candidate:',cls.pkg.name,'bytes:',cls.pkg.stat().st_size,'SHA256:',cls.package_hash,flush=True)
        # Manifest-only fixtures from actual dependency manifests, for planning only.
        cls.fixtures=cls.root/'fixtures';cls.fixtures.mkdir()
        for key in EXPECTED:
            name=key.split('.')[-1]
            source=REPO/'ai_node_plugins'/name/'plugin.json'
            with zipfile.ZipFile(cls.fixtures/(name+'.mhaiplugin'),'x') as archive:
                archive.writestr(key+'/plugin.json',source.read_bytes())
    def test_release_discovery_excludes_voice(self):
        self.assertFalse((VOICE/'plugin.json').exists())
        self.assertNotIn('voice_assistant',self.builder.discover_ai_node_plugins())
        self.assertFalse(self.meta['catalog']['visible'])
        self.assertFalse(self.meta['catalog']['auto_install'])
    def test_candidate_contract(self):
        dev=json.loads((VOICE/'plugin.dev.json').read_text(encoding='utf-8'))
        for key in ('id','entrypoint','type','api_version','targets','platforms','job_types','permissions','license'):
            self.assertEqual(self.meta[key],dev[key])
        self.assertEqual(self.meta['version'],'0.1.0-dev')
        self.assertFalse(self.meta['enabled_by_default'])
        self.assertEqual(self.meta['package_stage'],'inspection_only')
    def test_separate_runtimes(self):
        rt=self.meta['runtime'];self.assertEqual(rt['dependencies'],[])
        self.assertTrue(rt['isolated']);self.assertFalse(rt['models_bundled'])
        self.assertEqual(rt['provisioning_status'],'pending')
        self.assertEqual(rt['profiles']['piper']['dependencies'],['piper-tts==1.9.0'])
        self.assertEqual(rt['profiles']['wake']['dependencies'],['openwakeword==0.6.0'])
        self.assertNotEqual(rt['profiles']['piper']['runtime_base'],rt['profiles']['wake']['runtime_base'])
    def test_actual_archive_file_allowlist_and_integrity(self):
        prefix=self.meta['id']+'/'
        with zipfile.ZipFile(self.pkg) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()),{prefix+x for x in ['plugin.json','plugin.py',*CORE,*DOCS]})
            for name in ['plugin.py',*CORE,*DOCS]:
                self.assertEqual(archive.read(prefix+name),read_plain(VOICE,name))
            self.assertEqual(archive.read(prefix+'plugin.json'),read_plain(VOICE,'plugin.package.dev.json'))
    def test_cuda_lock_in_package(self):
        from windows_compute_node.runtime_support import voice_runtime as v
        lock = self.source/'requirements-piper-cuda.dev.lock'
        self.assertEqual({line for line in lock.read_text(encoding='utf-8').splitlines() if line and not line.startswith('#')},
                         set(v._lock_text(v.cuda_spec()).splitlines()))
        profile=self.meta['runtime']['optional_cuda_profile']
        self.assertEqual(set(profile['dependencies']),{w['name']+'=='+w['version'] for w in v.CUDA_WHEELS})
        self.assertFalse(profile['public_installation_allowed'])
    def test_public_install_still_refused(self):
        with self.assertRaisesRegex(PluginInstallError,'Produktionsinstallation noch nicht freigegeben'):
            self.installer.install(self.pkg)
    def test_checksum(self):
        digest,name=self.pkg.with_suffix(self.pkg.suffix+'.sha256').read_text(encoding='utf-8').split()
        self.assertEqual(digest,self.package_hash);self.assertEqual(name,self.pkg.name)
    def test_windows_inspection(self):
        self.assertEqual(self.installer.inspect_package(self.pkg),self.meta)
    def test_dependencies(self):
        self.assertEqual({x['id']:x['minimum_version'] for x in self.meta['dependencies']},EXPECTED)
        self.assertTrue(all(x['targets']==['windows_compute'] for x in self.meta['dependencies']))
        plan=resolve(self.installer,self.pkg,self.fixtures)
        ids=[x['plugin_id'] for x in plan]
        self.assertEqual(set(ids),set(EXPECTED)|{self.meta['id']})
        self.assertEqual(ids[-1],self.meta['id'])
        self.assertLess(ids.index('mediahub.python_runtime'),ids.index('mediahub.speech_to_text'))
        self.assertEqual(plan[-1]['sha256'],self.package_hash)
        print('VA007b dependency plan:', ' -> '.join(ids),flush=True)
    def test_missing_dependency_rejected(self):
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            with self.assertRaisesRegex(PluginInstallError,'Abhaengigkeit fehlt'):
                resolve(self.installer,self.pkg,Path(tmp))
    def test_old_dependency_rejected(self):
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            target=Path(tmp)
            for f in self.fixtures.glob('*.mhaiplugin'):
                shutil.copyfile(f,target/f.name)
            with zipfile.ZipFile(target/'interaktions_ki.mhaiplugin','w') as archive:
                doc=json.loads((REPO/'ai_node_plugins/interaktions_ki/plugin.json').read_text(encoding='utf-8'))
                doc['version']='0.0.1'
                archive.writestr(doc['id']+'/plugin.json',json.dumps(doc))
            with self.assertRaisesRegex(PluginInstallError,'zu alt'):
                resolve(self.installer,self.pkg,target)
    def test_no_runtime_or_installation(self):
        self.assertEqual(list(self.installer.plugin_root.iterdir()),[])
        self.assertEqual(list((self.root/'packages').glob('*.mhaiplugin')),[self.pkg])
        self.assertFalse((self.source/'models').exists())
        self.assertFalse((self.source/'tests').exists())
        self.assertFalse((self.source/'plugin.dev.json').exists())
        self.assertTrue((self.source/'THIRD_PARTY_LICENSES.md').is_file())
        self.assertTrue((self.source/'LICENSE').is_file())

def build_candidate(root):
    root=Path(root).resolve()
    if root.exists() or any(root==p or p in root.parents for p in (NODE,REPO)):
        raise ValueError('New external private candidate folder required')
    if (VOICE/'plugin.json').exists():
        raise ValueError('Voice release manifest present; review DEV gate')
    root.mkdir(parents=True,exist_ok=False)
    source=root/'stage'/'voice_assistant'
    stage_source(source)
    spec=importlib.util.spec_from_file_location('va007j_real_builder',REPO/'build_plugins.py')
    builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
    builder.RELEASE_DIR=root/'packages'
    with patch.object(builder.urllib.request,'urlopen',side_effect=AssertionError('network forbidden')):
        pkg=Path(builder.build_ai_node_plugin('voice_assistant',source)).resolve(strict=True)
    if pkg.parent!=builder.RELEASE_DIR.resolve() or pkg.suffix!='.mhaiplugin':
        raise ValueError('Unexpected candidate path')
    digest=hashlib.sha256(pkg.read_bytes()).hexdigest()
    sidecar=pkg.with_suffix(pkg.suffix+'.sha256').read_text(encoding='utf-8').split()
    if sidecar!=[digest,pkg.name]: raise ValueError('Candidate SHA256 sidecar mismatch')
    with zipfile.ZipFile(pkg) as z:
        expected={'mediahub.voice_assistant/'+n for n in ['plugin.json','plugin.py',*CORE,*DOCS]}
        if set(z.namelist())!=expected or len(z.namelist())!=len(expected) or z.testzip() is not None:
            raise ValueError('Candidate archive inventory mismatch')
        for name in expected:
            if z.read(name)!=(source/name.split('/',1)[1]).read_bytes(): raise ValueError('Candidate source mismatch: '+name)
    inst=ComputePluginInstaller(plugin_root=root/'inspection_only')
    meta=inst.inspect_package(pkg)
    if meta['package_stage']!='inspection_only' or meta['catalog']['auto_install'] is not False or meta['catalog']['visible'] is not False:
        raise ValueError('DEV gate missing')
    try: inst.install(pkg)
    except PluginInstallError as e:
        if 'Produktionsinstallation noch nicht freigegeben' not in str(e): raise
    else: raise ValueError('Public install unexpectedly allowed')
    (root/'candidate.json').write_text(json.dumps({'package':str(pkg),'sha256':digest,'public_install_blocked':True,'archive_files':len(expected)},indent=2),encoding='utf-8')

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--build-candidate': build_candidate(sys.argv[2])
    else: unittest.main(verbosity=2)
