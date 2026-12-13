"""Real Node loader/dispatcher with isolated release-manifest test fixtures."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
from windows_compute_node.plugins.loader import ComputePluginLoader
from windows_compute_node.workers.registry import WorkerRegistry
from windows_compute_node.workers.dispatcher import JobDispatcher
from windows_compute_node.jobs.queue import JobQueue
from windows_compute_node.hardware.resource_manager import ResourceManager
from windows_compute_node.service.node_lifecycle import WindowsNodeActivityController

PLUGIN = 'mediahub.voice_assistant'
JOB = 'voice_assistant_status'


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / 'plugins' / PLUGIN
        shutil.copytree(SOURCE, self.folder, ignore=shutil.ignore_patterns('__pycache__','tests'))
        # Keep real release manifest validation and dependency version checks.
        manifest = json.loads((SOURCE / 'plugin.json').read_text(encoding='utf-8'))
        for dependency in manifest['dependencies']:
            folder = self.folder.parent / dependency['id']
            folder.mkdir()
            (folder / 'plugin.json').write_text(json.dumps({
                'id': dependency['id'], 'version': dependency['minimum_version'],
            }), encoding='utf-8')
        self.enterContext(patch.dict('os.environ', {'MEDIAHUB_COMPUTE_RUNTIME': str(self.root)}))
        # Mock only external runtime readiness; no models or executables in these unit tests.
        self.enterContext(patch(
            'windows_compute_node.runtime_support.voice_release_registration.require_prepared'
        ))
        self.enterContext(patch(
            'windows_compute_node.runtime_support.python_runtime.inspect_managed_python',
            return_value={'ready': True},
        ))
        self.workers = WorkerRegistry()
        self.manager = ResourceManager(lambda: {})
        self.loader = ComputePluginLoader(plugin_root=self.folder.parent, workers=self.workers,
                                          resource_manager=self.manager)
        result = self.loader.load_plugin(self.folder)
        self.assertTrue(result['loaded'], result)
        self.instance = self.loader.instances[PLUGIN]
        self.addCleanup(self.instance.shutdown)
        self.jobs = JobQueue()
        self.activity = WindowsNodeActivityController(sleep_callback=self.loader.sleep_all,
                                                       wake_callback=self.loader.wake_all)
        self.dispatcher = JobDispatcher(jobs=self.jobs, workers=self.workers,
                                        runtime_dir=self.root, activity=self.activity,
                                        resource_manager=self.manager)

    def execute(self, payload=None, execution=None):
        job = self.jobs.create(job_type=JOB, payload=payload, execution=execution)
        return self.dispatcher.execute(job['job_id'])

    def status(self):
        result = self.execute()
        self.assertEqual(result['status'], 'completed', result)
        output = result['result']['output']
        json.dumps(output)
        return output

    def provider(self, plugin, job_type, **kwargs):
        metadata = kwargs.pop('metadata', {'plugin_id': plugin})
        self.workers.register(worker_id=plugin+'.worker', name=plugin, job_types=[job_type],
                              handler=kwargs.pop('handler', lambda _: self.fail('Provider invoked by status')),
                              metadata=metadata, **kwargs)

    def test_regular_manifest_and_draft_rejected(self):
        from windows_compute_node.runtime_support.voice_release_registration import validate_manifest
        validate_manifest(json.loads((SOURCE / 'plugin.json').read_text(encoding='utf-8')))
        with self.assertRaises(ValueError):
            validate_manifest(json.loads((SOURCE / 'plugin.dev.json').read_text(encoding='utf-8')))

    def test_real_dispatch(self):
        s = self.status()
        self.assertEqual(s['phase'], 'off')
        self.assertEqual(s['stage'], 'VA-005f.4')
        self.assertEqual(s['providers']['text_to_speech']['default_voice'], 'jarvis-high')
        self.assertTrue(s['providers']['text_to_speech']['adapter_implemented'])
        self.assertFalse(s['providers']['text_to_speech']['inference_verified'])
        self.assertFalse(s['providers']['text_to_speech']['worker_available'])
        self.assertIn(s['providers']['wake_word']['reason'], ('managed_python_missing', 'voice_venv_missing', 'voice_venv_not_isolated', 'runtime_files_present_unverified'))
        self.assertEqual(s['providers']['wake_word']['default_phrase'], 'Hey Jarvis')
        self.assertFalse(s['providers']['wake_word']['worker_available'])
        self.assertTrue(s['providers']['wake_word']['adapter_implemented'])
        self.assertFalse(s['providers']['wake_word']['inference_verified'])
        self.assertFalse(s['capture_requested'])
        self.assertFalse(s['dialog_available'])
        self.assertEqual(s['providers']['capture']['reason'], 'local_opt_in_required')
        self.assertEqual(self.activity.status()['active_jobs'], 0)

    def test_missing_and_late_registration(self):
        self.assertFalse(self.status()['providers']['chat']['worker_available'])
        self.provider('mediahub.interaktions_ki', 'chat')
        p = self.status()['providers']['chat']
        self.assertTrue(p['worker_available'])
        self.assertFalse(p['inference_verified'])
        self.workers.unregister('mediahub.interaktions_ki.worker')
        self.assertFalse(self.status()['providers']['chat']['worker_available'])

    def test_disabled_unhealthy_and_nonexecutable(self):
        for kw in ({'enabled':False}, {'healthy':False}, {'handler':None}):
            self.provider('mediahub.speech_to_text', 'speech_to_text', **kw)
            self.assertFalse(self.status()['providers']['speech_to_text']['worker_available'])

    def test_engine_unavailable_and_wrong_identity(self):
        for meta in ({'plugin_id':'mediahub.speech_to_text','engine':{'available':False}},
                     {'plugin_id':'other'}):
            self.provider('mediahub.speech_to_text','speech_to_text',metadata=meta)
            self.assertFalse(self.status()['providers']['speech_to_text']['worker_available'])
        self.provider('mediahub.speech_to_text','wrong_job')
        self.assertFalse(self.status()['providers']['speech_to_text']['worker_available'])

    def test_sleep_wake_no_capture(self):
        self.status()
        self.assertTrue(self.activity.sleep())
        self.assertEqual(self.instance.handle({'job_type':JOB,'payload':{}})['phase'],'suspended')
        self.assertEqual(self.status()['phase'],'off')
        self.assertFalse(self.status()['capture_requested'])

    def test_mutation_and_gpu_rejected(self):
        self.assertEqual(self.execute({'manual':True})['status'],'failed')
        self.assertEqual(self.execute(execution={'backend':'cuda'})['status'],'failed')
        self.assertEqual(self.status()['phase'],'off')

    def test_shutdown_old_handler_rejected(self):
        name = self.instance._core_name
        self.assertIn(name,sys.modules)
        self.assertEqual(self.loader.shutdown_all(),{})
        self.assertNotIn(name,sys.modules)
        self.assertEqual(self.execute()['status'],'failed')

    def test_reload_and_module_isolation(self):
        old = self.instance
        old_name = old._core_name
        self.loader.shutdown_all()
        with patch.dict(sys.modules, {'settings':SimpleNamespace(), 'voice_control':SimpleNamespace()}):
            fresh = ComputePluginLoader(plugin_root=self.folder.parent,workers=self.workers,
                                        resource_manager=self.manager)
            self.assertTrue(fresh.load_plugin(self.folder)['loaded'])
            self.addCleanup(fresh.shutdown_all)
            new = fresh.instances[PLUGIN]
            self.assertNotEqual(old_name,new._core_name)
            self.assertNotIn(old_name,sys.modules)
            old.shutdown()
            self.assertEqual(self.status()['phase'],'off')


if __name__ == '__main__':
    unittest.main(verbosity=2)
