"""DEV node entrypoint: submitted jobs and trusted local-only voice controls."""
import importlib
import importlib.util
import sys
from pathlib import Path
from threading import RLock, Lock
from uuid import uuid4

PLUGIN_ID = 'mediahub.voice_assistant'
WORKER_ID = PLUGIN_ID + '.worker'
JOB_TYPE = 'voice_assistant_status'
DIALOG_JOB = 'voice_assistant_dialog'


def _load_core():
    # The Node loader temporarily modifies sys.path, and does not isolate generic
    # module names. Give each plugin instance its own package, including on reload.
    name = '_mediahub_voice_core_' + uuid4().hex
    folder = Path(__file__).resolve().parent / 'mediahub_voice_core'
    spec = importlib.util.spec_from_file_location(
        name, folder / '__init__.py', submodule_search_locations=[str(folder)])
    if spec is None or spec.loader is None:
        raise ImportError('Voice core unavailable')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        controller = importlib.import_module(name + '.voice_control').VoiceController()
        return name, controller
    except BaseException:
        _unload_core(name)
        raise


def _unload_core(name):
    if name:
        for key in list(sys.modules):
            if key == name or key.startswith(name + '.'):
                sys.modules.pop(key, None)


class MediaHubVoiceAssistantPlugin:
    def __init__(self):
        self._lock = RLock()
        self._state = 'new'
        self._workers = None
        self._core_name = None
        self._controller = None
        self._piper = None
        self._dialog = None
        self._dialog_enabled = False
        self._dialog_lock = Lock()
        self._local = None
        self._applied_profile = None

    def register(self, context):
        with self._lock:
            if self._state != 'new':
                raise RuntimeError('Voice Assistant already registered or retired')
            if context.get('plugin_id') != PLUGIN_ID:
                raise ValueError('Unexpected Voice Assistant plugin ID')
            self._workers = context['workers']
            self._core_name, self._controller = _load_core()
            try:
                if context.get('resource_manager') is not None:
                    lifecycle = importlib.import_module(self._core_name + '.piper_lifecycle')
                    wake = importlib.import_module(self._core_name + '.wake_runtime')
                    assets = importlib.import_module(self._core_name + '.reviewed_assets')
                    self._piper = lifecycle.PiperLifecycle(assets.provider_base(wake.runtime_base(), 'piper'), context['resource_manager'])
                dialog = importlib.import_module(self._core_name + '.node_dialog')
                self._dialog = dialog.NodeDialog(self._workers, context.get('resource_manager'), self._piper)
                local = importlib.import_module(self._core_name + '.local_service')
                self._local = local.LocalVoiceService(self._controller, self._dialog, self._piper, self._dialog_lock)
                self._workers.register(
                    worker_id=WORKER_ID, name=('MediaHub Voice Assistant' if context['plugin_version'] in ('0.1.0', '0.1.1') else 'MediaHub Voice Assistant DEV'),
                    job_types=[JOB_TYPE, DIALOG_JOB], handler=self.handle,
                    metadata={'plugin_id': PLUGIN_ID,
                              'plugin_version': context['plugin_version'],
                              'execution_modes': ['cpu'], 'dev_status_only': False})
            except BaseException:
                self.shutdown()
                raise
            self._state = 'ready'

    def _provider(self, plugin_id, job_type):
        worker = self._workers.get(plugin_id + '.worker')
        if worker is None:
            return {'worker_available': False, 'reason': 'not_registered'}
        metadata = worker.get('metadata', {})
        if metadata.get('plugin_id') != plugin_id or job_type not in worker.get('job_types', []):
            return {'worker_available': False, 'reason': 'identity_or_job_type_mismatch'}
        if not (worker.get('enabled') and worker.get('healthy') and worker.get('executable')):
            return {'worker_available': False, 'reason': 'worker_not_ready'}
        engine = metadata.get('engine')
        if isinstance(engine, dict) and engine.get('available') is False:
            return {'worker_available': False, 'reason': 'engine_not_ready'}
        # Registry admission is not evidence that a model can actually run.
        return {'worker_available': True, 'reason': 'registered_healthy', 'inference_verified': False}

    def _wake_status(self):
        runtime = importlib.import_module(self._core_name + '.wake_runtime')
        assets = importlib.import_module(self._core_name + '.reviewed_assets')
        return runtime.status(assets.provider_base(runtime.runtime_base(), 'wake'))

    def _tts_status(self):
        wake = importlib.import_module(self._core_name + '.wake_runtime')
        runtime = importlib.import_module(self._core_name + '.piper_runtime')
        assets = importlib.import_module(self._core_name + '.reviewed_assets')
        return runtime.status(assets.provider_base(wake.runtime_base(), 'piper'))

    def _profile_module(self):
        if self._state not in ('ready', 'sleeping'):
            raise RuntimeError('voice_profile_plugin_not_ready')
        return importlib.import_module(self._core_name + '.voice_profile')

    def local_profile_read(self, path):
        """Trusted local host path only; not exposed through public jobs."""
        from dataclasses import asdict
        with self._lock:
            return asdict(self._profile_module().load_profile(path))

    def local_profile_save(self, path, profile, *, expected):
        """Save preferences only, with stale-window protection; never activate."""
        import json
        from dataclasses import asdict
        with self._lock:
            module = self._profile_module()
            status = self._local.status()
            if status['running'] or status['cleanup_uncertain']:
                raise RuntimeError('Sprachbetrieb vor dem Speichern stoppen.')
            if asdict(module.load_profile(path)) != expected:
                raise RuntimeError('Sprachprofil wurde inzwischen geändert. Fenster erneut öffnen.')
            candidate = module.decode_profile(json.dumps({'version': module.VERSION, 'profile': profile},
                                                         allow_nan=False).encode('utf-8'))
            module.save_profile(path, candidate)
            if self._applied_profile is not None and not self._local.status()['running']:
                self._applied_profile = None
                self._dialog.local_profile = None

    def local_profile_devices(self):
        """Enumerate device names only, without opening waveIn or recording."""
        with self._lock:
            self._profile_module()
            if sys.platform != 'win32':
                raise RuntimeError('Windows-Mikrofone nur unter Windows verfügbar')
            capture = importlib.import_module(self._core_name + '.windows_capture')
            return capture.mic_devices(capture.winmm())

    def local_live_status(self):
        """Trusted local snapshot only; never wait behind inference or maintenance."""
        if not self._lock.acquire(blocking=False):
            return {'state': 'busy'}
        try:
            if self._state not in ('ready', 'sleeping'):
                return {'state': self._state}
            snapshot = self._controller.snapshot()
            return {'state': self._state, 'phase': snapshot.ticket.phase.value,
                    'capture_requested': snapshot.capture_requested,
                    'dialog_enabled': self._dialog_enabled,
                    'local_profile_applied': self._applied_profile is not None,
                    'piper_requested_backend': (self._applied_profile.piper_backend
                        if self._applied_profile is not None and self._applied_profile.tts_enabled else None),
                    'piper_last_backend': (getattr(self._piper, 'last_backend', None)
                        if self._applied_profile is not None and self._applied_profile.tts_enabled else None),
                    'local': self._local.status(),
                    'playback_visual': self._local.playback_visual(),
                    'speech_registered': self._provider('mediahub.speech_to_text', 'speech_to_text')['worker_available'],
                    'chat_registered': self._provider('mediahub.interaktions_ki', 'chat')['worker_available']}
        finally:
            self._lock.release()

    def local_profile_preflight(self, path, mode, *, expected=None):
        """Read-only admission checks, not a proof of inference or asset readiness."""
        if not self._lock.acquire(blocking=False):
            return {'ok': False, 'reason': 'node_busy', 'activation_verified': False}
        try:
            if self._state != 'ready':
                return {'ok': False, 'reason': 'node_not_ready', 'activation_verified': False}
            status = self._local.status()
            if status['running'] or status['cleanup_uncertain']:
                return {'ok': False, 'reason': 'stop_voice_first', 'activation_verified': False}
            profile = self._profile_module().load_profile(path)
            if expected is not None:
                from dataclasses import asdict
                if asdict(profile) != expected:
                    return {'ok': False, 'reason': 'profile_changed', 'activation_verified': False}
            profile.activation_settings(mode)
            devices = self.local_profile_devices()
            if not devices:
                return {'ok': False, 'reason': 'no_microphone', 'activation_verified': False}
            device = profile.resolve_microphone(devices)
            self._dialog.worker('mediahub.speech_to_text', 'speech_to_text')
            self._dialog.worker('mediahub.interaktions_ki', 'chat')
            return {'ok': True, 'reason': 'basic_checks_only', 'device': device,
                    'activation_verified': False, 'provider_preferences': profile.provider_preferences()}
        finally:
            self._lock.release()

    def local_profile_apply(self, path, *, expected, voice_spec=None, piper_cuda=None):
        """Trusted local host only. Prepare preferences without starting capture.

        voice_spec and CUDA budget come from reviewed local provisioning, not JSON.
        Does not enable submitted/public voice jobs or reconfigure other providers.
        """
        from dataclasses import asdict
        with self._lock:
            if self._state != 'ready' or self._dialog_enabled:
                raise RuntimeError('voice_profile_requires_idle_local_only')
            status = self._local.status()
            if status['running'] or status['cleanup_uncertain']:
                raise RuntimeError('stop_voice_first')
            if not self._dialog_lock.acquire(blocking=False):
                raise RuntimeError('voice_dialog_busy')
            try:
                self._applied_profile = None
                self._dialog.local_profile = None
                profile = self._profile_module().load_profile(path)
                if asdict(profile) != expected:
                    raise RuntimeError('profile_changed')
                if not profile.enabled:
                    return {'applied': False, 'reason': 'disabled', 'inference_verified': False}
                speech = self._dialog.worker('mediahub.speech_to_text', 'speech_to_text')['handler']
                chat = self._dialog.worker('mediahub.interaktions_ki', 'chat')['handler']
                speech_result = speech.voice_profile_check(profile.speech_backend)
                chat_result = chat.voice_profile_check(profile.chat_backend, profile.chat_context)
                piper_result = 'disabled'
                if profile.tts_enabled:
                    if self._piper is None or voice_spec is None or voice_spec.voice_id != profile.tts.voice_id:
                        raise RuntimeError('reviewed_voice_spec_required')
                    runtime = importlib.import_module(self._core_name + '.wake_runtime')
                    if runtime.check_layout(self._piper.base) != 'runtime_files_present_unverified':
                        raise RuntimeError('voice_piper_runtime_missing')
                    options = {}
                    if piper_cuda is not None:
                        if not isinstance(piper_cuda, dict) or set(piper_cuda) != {'device_id','budget_mib','warm_mib'}:
                            raise ValueError('invalid_piper_cuda_config')
                        options = dict(piper_cuda)
                    if profile.piper_backend == 'cpu':
                        options = {}
                    if profile.piper_backend == 'cuda' and not options and not profile.piper_cpu_fallback:
                        raise RuntimeError('voice_piper_cuda_not_configured')
                    self._piper.configure(voice_spec, backend=profile.piper_backend,
                        cpu_fallback=profile.piper_cpu_fallback, tts_settings=profile.tts, **options)
                    candidate = self._piper.cuda
                    if candidate is not None and candidate.ready():
                        piper_result = 'cuda_candidate'
                    elif profile.piper_backend == 'cpu' or profile.piper_cpu_fallback:
                        piper_result = 'cpu_candidate'
                    else:
                        raise RuntimeError('voice_piper_cuda_not_ready')
                self._dialog.local_profile = profile
                self._applied_profile = profile
                return {'applied': True, 'speech':speech_result, 'chat':chat_result,
                        'piper':piper_result, 'inference_verified':False, 'capture_started':False}
            finally:
                self._dialog_lock.release()

    def configure_dialog(self, *, enabled=False, spec=None, speech_model="medium", speech_idle_seconds=300, chat_idle_seconds=300, **profile):
        # Trusted local DEV configuration only; never callable via a job payload.
        with self._lock:
            if self._state != 'ready' or type(enabled) is not bool:
                raise ValueError('invalid_dialog_configuration')
            dialog = importlib.import_module(self._core_name + '.node_dialog')
            if not isinstance(speech_model, str) or speech_model not in dialog.SPEECH_MODELS:
                raise ValueError('invalid_speech_model')
            if any(type(n) is not int or not 10 <= n <= 3600 for n in (speech_idle_seconds, chat_idle_seconds)):
                raise ValueError('invalid_voice_idle_seconds')
            if self._local.status()['running'] or self._local.status()['cleanup_uncertain']:
                raise RuntimeError('stop_local_voice_before_configuration')
            self._dialog_enabled = False
            self._applied_profile = None
            self._dialog.local_profile = None
            if spec is not None:
                if self._piper is None:
                    raise RuntimeError('piper_unavailable')
                tts = importlib.import_module(self._core_name + '.piper_tts')
                # Voice-only defaults from VA-005e.5; explicit local choices override them.
                profile.setdefault('backend', 'cpu')
                profile.setdefault('tts_settings', tts.TtsSettings(voice_id=spec.voice_id,
                    speed=0.9, volume=0.9, noise_factor=0.5, rhythm_factor=0.5))
                self._piper.configure(spec, **profile)
            elif profile:
                raise ValueError('missing_voice_spec')
            self._dialog.speech_model = speech_model
            self._dialog.speech_idle_seconds = speech_idle_seconds
            self._dialog.chat_idle_seconds = chat_idle_seconds
            self._dialog_enabled = enabled

    def local_profile_start(self, path, mode, *, expected, activity, voice_spec=None,
                            piper_cuda=None, wake_model=None, wake_runtime_base=None, chat_session=None, chat_history=None):
        """Explicit trusted local host activation; never a submitted job or HTTP route.

        Host must supply reviewed asset specs and a snapshot of the saved profile.
        The same lock protects profile verification, application and capture start.
        A lifecycle admission spans the entire transition, not the idle listening loop.
        """
        if not callable(getattr(activity,'try_begin_local_job',None)) or not activity.try_begin_local_job():
            raise RuntimeError('local_voice_node_not_awake_or_busy')
        try:
            with self._lock:
                if sys.platform != 'win32': raise RuntimeError('windows_capture_required')
                if self._state != 'ready' or self._dialog_enabled:
                    raise RuntimeError('voice_profile_requires_idle_local_only')
                status = self._local.status()
                if status['running'] or status['cleanup_uncertain']:
                    raise RuntimeError('stop_voice_first')
                # Refuse stale/disabled profiles and unavailable devices before provider configuration.
                preflight = self.local_profile_preflight(path, mode, expected=expected)
                if not preflight['ok']:
                    raise RuntimeError(preflight['reason'])
                profile = self._profile_module().load_profile(path)
                from dataclasses import asdict
                if asdict(profile) != expected: raise RuntimeError('profile_changed')
                settings = profile.activation_settings(mode)
                # No caller-supplied device index or settings override.
                if mode == 'manual' and (wake_model is not None or wake_runtime_base is not None):
                    raise ValueError('wake_model_requires_wake_mode')
                if mode == 'wake' and wake_model is None:
                    raise ValueError('reviewed_wake_model_required')
                if chat_history is not None:
                    if chat_session is None: raise ValueError('history_requires_chat_session')
                    chat_history=importlib.import_module(self._core_name+'.node_dialog').validate_history(chat_history)
                applied = self.local_profile_apply(path, expected=expected, voice_spec=voice_spec,
                                                   piper_cuda=piper_cuda)
                if not applied['applied']:
                    raise RuntimeError('voice_profile_not_applied')
                try:
                    self._launch_local_locked(activity=activity, device=preflight['device'],
                        settings=settings, wake_model=wake_model, capture_settings=profile.capture,
                        wake_runtime_base=wake_runtime_base, chat_session=chat_session, chat_history=chat_history)
                except BaseException:
                    self._applied_profile = None
                    self._dialog.local_profile = None
                    raise
                return {'accepted': True, 'mode': mode, 'capture_verified': False,
                        'inference_verified': False, 'profile': applied}
        finally:
            activity.end_job()

    def local_profile_start_reviewed(self, path, mode, *, expected, activity, chat_session=None, chat_history=None):
        """Local UI entry point. Never accepts asset paths or hashes from the UI."""
        from dataclasses import asdict
        with self._lock:
            if self._state != 'ready':
                raise RuntimeError('node_not_ready')
            profile = self._profile_module().load_profile(path)
            if asdict(profile) != expected:
                raise RuntimeError('profile_changed')
            runtime = importlib.import_module(self._core_name + '.wake_runtime')
            assets = importlib.import_module(self._core_name + '.reviewed_assets')
            options = assets.resolve(runtime.runtime_base(), profile, mode,
                                     resource_manager=getattr(self._piper, 'manager', None))
        if chat_session is not None: options['chat_session']=chat_session
        if chat_history is not None: options['chat_history']=chat_history
        return self.local_profile_start(path, mode, expected=expected, activity=activity, **options)

    def network_inference(self, path, action, payload, *, activity):
        """Authenticated host bridge only; no microphone, playback or downloads."""
        import base64
        from dataclasses import replace
        if not activity.try_begin_local_job():
            raise RuntimeError('voice_node_busy_or_asleep')
        try:
            with self._lock:
                if self._state != 'ready' or self._local.status()['running'] or self._local.status()['cleanup_uncertain']:
                    raise RuntimeError('stop_local_voice_first')
                if not self._dialog_lock.acquire(blocking=False):
                    raise RuntimeError('voice_dialog_busy')
                try:
                    profile = self._profile_module().load_profile(path)
                    if not profile.enabled:
                        raise RuntimeError('voice_profile_disabled')
                    job = uuid4().hex
                    if action == 'transcribe':
                        if not (profile.manual_allowed or profile.wake_allowed):
                            raise RuntimeError('activation_not_allowed')
                        dialog = importlib.import_module(self._core_name + '.node_dialog')
                        audio = dialog.decode_audio(payload['audio_wav_b64'])
                        import tempfile
                        worker = self._dialog.worker('mediahub.speech_to_text', 'speech_to_text')
                        selected = worker['handler'].voice_profile_check(profile.speech_backend)
                        mode = 'gpu' if selected['backend'] == 'cuda' else 'cpu'
                        options = {'language': 'de', 'model': profile.speech_model,
                                   'compute_type': 'float16' if mode == 'gpu' else 'int8',
                                   'local_files_only': True, 'reuse_model': payload['reuse_model'],
                                   'vad_filter': payload['vad_filter'], 'hotwords': payload['hotwords'] or None}
                        with tempfile.TemporaryDirectory(prefix='mh_network_voice_') as folder:
                            audio_path = Path(folder) / 'utterance.wav'
                            audio_path.write_bytes(audio)
                            result = self._dialog.invoke('mediahub.speech_to_text', 'speech_to_text',
                                {'input': str(audio_path), 'options': options}, job, {'mode': mode},
                                local_idle_seconds=profile.speech_idle_seconds)
                        trans = result.get('transcription') or {}
                        if not isinstance(trans.get('text'), str):
                            raise RuntimeError('invalid_transcription')
                        return {'text': trans['text'], 'language': trans.get('language')}
                    if action == 'chat':
                        result = self._dialog.invoke('mediahub.interaktions_ki', 'chat',
                            {'messages': payload['messages']}, job, {}, local_idle_seconds=profile.chat_idle_seconds,
                            local_voice_profile=(profile.chat_backend, profile.chat_context))
                        answer = result.get('text')
                        if not isinstance(answer, str) or not answer.strip() or result.get('tool_calls'):
                            raise RuntimeError('invalid_chat_answer')
                        return {'text': answer}
                    if action != 'synthesize' or not profile.tts_enabled:
                        raise RuntimeError('voice_tts_disabled')
                    if self._piper is None:
                        raise RuntimeError('piper_unavailable')
                    runtime = importlib.import_module(self._core_name + '.wake_runtime')
                    assets = importlib.import_module(self._core_name + '.reviewed_assets')
                    tts = importlib.import_module(self._core_name + '.piper_tts')
                    text = tts.checked_text(payload['text'])
                    # Resolver requires an activation mode; no actual local activation is made.
                    # Only use reviewed installed Piper assets, not any browser-supplied path.
                    if self._applied_profile != profile or self._piper.spec is None or self._piper.failed:
                        options = assets.resolve(runtime.runtime_base(), replace(profile, manual_allowed=True), 'manual',
                                                 resource_manager=self._piper.manager)
                        self._piper.configure(options['voice_spec'], backend=profile.piper_backend,
                            cpu_fallback=profile.piper_cpu_fallback, tts_settings=profile.tts,
                            **options.get('piper_cuda', {}))
                        self._applied_profile = profile
                    audio = self._piper.synthesize(text, profile.tts)
                    if not isinstance(audio, tts.PcmAudio):
                        raise RuntimeError('invalid_piper_audio')
                    return {'audio_wav_b64': base64.b64encode(audio.wav_bytes()).decode('ascii'),
                            'backend': self._piper.last_backend, 'played': False}
                finally:
                    self._dialog_lock.release()
        finally:
            activity.end_job()

    def local_chat_events(self, session, after, history=None):
        with self._lock:
            if self._local is None: return {'matched':False,'running':False,'events':[]}
            return self._local.chat_events(session,after,history)

    def local_chat_stop(self, session, after):
        with self._lock:
            if self._local is None: return {'matched':False,'running':False,'events':[]}
            state=self._local.chat_events(session,after)
            if state['matched']:
                self._local.stop()
                return self._local.chat_events(session,after)
            return state

    def start_local(self, *, activity, device=-1, settings, wake_model=None, capture_settings=None, wake_runtime_base=None):
        """Legacy explicit DEV activation. Keep submitted-job policy unchanged."""
        if not callable(getattr(activity,'try_begin_local_job',None)) or not activity.try_begin_local_job():
            raise RuntimeError('local_voice_node_not_awake_or_busy')
        try:
            with self._lock:
                if self._state != 'ready' or not self._dialog_enabled:
                    raise RuntimeError('local_voice_disabled')
                self._launch_local_locked(activity=activity, device=device, settings=settings,
                    wake_model=wake_model, capture_settings=capture_settings, wake_runtime_base=wake_runtime_base)
        finally:
            activity.end_job()

    def _launch_local_locked(self, *, activity, device, settings, wake_model, capture_settings, wake_runtime_base, chat_session=None, chat_history=None):
        """Internal shared launch path; caller holds plugin lock and lifecycle admission."""
        if sys.platform != 'win32': raise RuntimeError('windows_capture_required')
        cfg=importlib.import_module(self._core_name + '.settings')
        if not isinstance(settings,cfg.VoiceSettings): raise TypeError('VoiceSettings required')
        self._dialog.worker('mediahub.speech_to_text','speech_to_text')
        self._dialog.worker('mediahub.interaktions_ki','chat')
        if settings.tts_enabled and (self._piper is None or self._piper.spec is None or self._piper.failed):
            raise RuntimeError('local_voice_tts_not_configured')
        wake_factory=None
        if settings.wake_word_enabled:
            runtime=importlib.import_module(self._core_name + '.wake_runtime')
            model=importlib.import_module(self._core_name + '.wake_word')
            if not isinstance(wake_model,model.WakeModel) or wake_model.phrase.strip().casefold()!=settings.wake_word.strip().casefold():
                raise ValueError('wake_model_mismatch')
            wake_model.verify()
            base=runtime.runtime_base() if wake_runtime_base is None else Path(wake_runtime_base)
            if not base.is_absolute(): raise ValueError('wake_runtime_base_must_be_absolute')
            base=base.resolve()
            if runtime.check_layout(base)!='runtime_files_present_unverified': raise RuntimeError('wake_runtime_unavailable')
            wake_factory=runtime.ResidentWakeFactory(base,wake_model)
        elif wake_model is not None or wake_runtime_base is not None: raise ValueError('wake_model_requires_wake_mode')
        self._local.start(activity,device,settings,wake_factory=wake_factory,capture_settings=capture_settings,
                          wake_close=wake_factory.close if wake_factory is not None else None, chat_session=chat_session, chat_history=chat_history)

    def stop_local(self):
        with self._lock:
            if self._local is not None: self._local.stop()

    def handle(self, request):
        with self._lock:
            if self._state not in ('ready', 'sleeping'):
                raise RuntimeError('Voice Assistant retired or not registered')
            if request.get('job_type') == DIALOG_JOB:
                if self._state != 'ready' or not self._dialog_enabled:
                    raise RuntimeError('dialog_disabled')
                if request.get('execution', {}).get('backend', 'auto') not in ('auto', 'cpu'):
                    raise ValueError('dialog_execution_policy_local_only')
                if not self._dialog_lock.acquire(blocking=False): raise RuntimeError('voice_dialog_busy')
                try:
                    return self._dialog.run(request.get('payload'), request['job_id'])
                finally:
                    self._dialog_lock.release()
            if request.get('job_type') != JOB_TYPE or request.get('payload') != {}:
                raise ValueError('Only an empty read-only voice status request is supported')
            execution = request.get('execution', {})
            if not isinstance(execution, dict) or execution.get('backend', 'cpu') not in ('auto', 'cpu'):
                raise ValueError('Voice status requires CPU or auto')
            snap = self._controller.snapshot()
            return {'status': 'completed', 'stage': 'VA-005f.4', 'node_state': self._state,
                    'phase': snap.ticket.phase.value, 'capture_requested': snap.capture_requested, 'local_voice': self._local.status(),
                    'dialog_available': self._dialog_enabled and self._state == 'ready' and self._provider('mediahub.interaktions_ki', 'chat')['worker_available'], 'providers': {
                        'speech_to_text': self._provider('mediahub.speech_to_text', 'speech_to_text'),
                        'chat': self._provider('mediahub.interaktions_ki', 'chat'),
                        'capture': {'worker_available': False, 'reason': 'local_opt_in_required', 'adapter_implemented': True},
                        'text_to_speech': self._tts_status(),
                        'wake_word': self._wake_status()}}

    def sleep(self):
        with self._lock:
            if self._state == 'ready':
                self.stop_local()
                if self._piper is not None:
                    self._piper.sleep()
                self._applied_profile = None
                self._dialog.local_profile = None
                self._controller.suspend()
                self._state = 'sleeping'

    def wake(self):
        with self._lock:
            if self._state == 'sleeping':
                # No activation, capture, or work on a Node heartbeat.
                if self._piper is not None:
                    self._piper.wake()
                self._controller.resume()
                self._state = 'ready'

    def shutdown(self):
        with self._lock:
            if self._state == 'closed':
                return
            self.stop_local()
            if self._piper is not None:
                self._piper.close()
                self._piper = None
            if self._controller is not None:
                self._controller.close()
            self._dialog_enabled = False
            self._applied_profile = None
            self._dialog = None
            self._state = 'closed'
            _unload_core(self._core_name)
            self._core_name = None
            # Loader owns registry retirement. Never unregister a newer instance.
