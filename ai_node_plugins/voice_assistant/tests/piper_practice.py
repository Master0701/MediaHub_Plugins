"""VA-004b: isolated CPU/CUDA comparison. Never installs or controls the Node."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import threading
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core.piper_tts import (PiperEngine, PiperModel, PiperError,
    TtsSettings, VOICE_SOURCES)

ORT_VERSION = '1.20.0'
TEXTS = (
    'Guten Morgen. Ich bin Jarvis, Ihr persönlicher Assistent.',
    'Die Sprachsteuerung ist bereit. Wie kann ich Ihnen helfen?',
    'MediaHub hat die Bibliothek geprüft. Alle gewünschten Dateien sind verfügbar. Die Beleuchtung kann jetzt gesteuert werden.',
)


def expected_provider(backend):
    if backend not in ('cpu', 'cuda'):
        raise ValueError('invalid_backend')
    return 'CUDAExecutionProvider' if backend == 'cuda' else 'CPUExecutionProvider'


def provider_check(providers, backend):
    target = expected_provider(backend)
    if not providers or providers[0] != target:
        raise PiperError('requested_provider_not_active: ' + repr(providers))
    if backend == 'cpu' and 'CUDAExecutionProvider' in providers:
        raise PiperError('unexpected_cuda_provider')


def profile_counts(events, backend):
    # ORT profiling reports the execution provider for actual Node kernel events.
    counts = Counter(e.get('args', {}).get('provider') for e in events
                     if e.get('cat') == 'Node' and e.get('args', {}).get('provider'))
    if counts[expected_provider(backend)] <= 0:
        raise PiperError('no_execution_evidence_for_requested_provider')
    if backend == 'cpu' and counts['CUDAExecutionProvider']:
        raise PiperError('unexpected_cuda_execution')
    return dict(counts)


def metrics(wall, cpu, seconds, cores):
    if wall <= 0 or seconds <= 0 or cpu < 0 or cores < 1:
        raise ValueError('invalid_measurement')
    return {'wall_s': wall, 'process_cpu_s': cpu, 'audio_s': seconds,
            'real_time_factor': wall / seconds,
            'cpu_percent_one_core': 100 * cpu / wall,
            'cpu_percent_machine': 100 * cpu / wall / cores}


def gpu_memory(uuid):
    if not uuid:
        return None
    try:
        result = subprocess.run(['nvidia-smi', '-i', uuid,
            '--query-gpu=memory.used,memory.free,memory.total', '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=5, check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        fields = [int(x.strip()) for x in result.stdout.strip().split(',')]
        if len(fields) != 3 or min(fields) < 0:
            return None
        return dict(zip(('used_mib', 'free_mib', 'total_mib'), fields))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


@contextmanager
def dll_paths(backend):
    # The only added DLL directories are from this isolated GPU venv.
    handles = []
    old = os.environ.get('PATH', '')
    try:
        if backend == 'cuda' and os.name == 'nt':
            site = Path(sys.prefix) / 'Lib' / 'site-packages'
            directories = sorted({str(p.parent) for p in site.rglob('*.dll')
                                  if p.relative_to(site).parts[0].lower().startswith('nvidia')})
            if not directories:
                raise PiperError('isolated_nvidia_dlls_missing')
            os.environ['PATH'] = os.pathsep.join(directories + [old])
            for d in directories:
                handles.append(os.add_dll_directory(d))
        yield
    finally:
        for h in handles:
            h.close()
        os.environ['PATH'] = old


class SampleMonitor:
    def __init__(self, process, gpu_uuid):
        self.process, self.uuid = process, gpu_uuid
        self.samples = []
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def sample(self):
        self.samples.append({'time_s': time.monotonic(),
                             'rss_mib': self.process.memory_info().rss / 1048576,
                             'gpu': gpu_memory(self.uuid)})

    def _loop(self):
        while not self.stop_event.is_set():
            self.sample()
            self.stop_event.wait(.25)

    def __enter__(self):
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop_event.set()
        self.thread.join(6)
        self.sample()


def run(spec, backend, output, uuid):
    import importlib.metadata as md
    import psutil
    import onnxruntime as ort
    if ort.__version__ != ORT_VERSION:
        raise PiperError('unexpected_ort_version')
    # Do not accept coexistence of two conflicting distributions.
    installed = {d.metadata['Name'].lower().replace('_', '-') for d in md.distributions()}
    target = 'onnxruntime-gpu' if backend == 'cuda' else 'onnxruntime'
    other = 'onnxruntime' if backend == 'cuda' else 'onnxruntime-gpu'
    if target not in installed or other in installed:
        raise PiperError('onnxruntime_distribution_conflict')
    if backend == 'cuda' and (not uuid or os.environ.get('CUDA_VISIBLE_DEVICES') != uuid):
        raise PiperError('explicit_cuda_device_required')
    if expected_provider(backend) not in ort.get_available_providers():
        raise PiperError('provider_unavailable')
    spec.verify()
    process = psutil.Process()
    cores = os.cpu_count() or 1
    report = {'voice_id': spec.voice_id, 'backend': backend, 'gpu_uuid': uuid,
              'ort_version': ort.__version__, 'piper_version': md.version('piper-tts'),
              'logical_cores': cores, 'timings_profiled': False,
              'gpu_memory_scope': 'whole selected GPU, not process attribution',
              'jobs': [], 'status': 'incomplete'}
    session_factory = ort.InferenceSession
    sessions = []
    profiling = False

    def create_session(*args, **kwargs):
        args = list(args)
        options = args[1] if len(args) > 1 else kwargs.get('sess_options')
        if options is None:
            options = ort.SessionOptions()
        if len(args) > 1:
            args[1] = options
        else:
            kwargs['sess_options'] = options
        options.intra_op_num_threads = min(4, cores)
        options.inter_op_num_threads = 1
        if profiling:
            options.enable_profiling = True
            options.profile_file_prefix = str(output / 'ort_profile')
        session = session_factory(*args, **kwargs)
        provider_check(session.get_providers(), backend)
        session.disable_fallback()
        sessions.append(session)
        return session

    # Reuse the production PCM adapter. In the benchmark only, override the
    # Piper load flag and set session options; production remains CPU-only.
    with dll_paths(backend), patch.object(ort, 'InferenceSession', create_session):
        from piper_tts import PiperVoice
        original_load = PiperVoice.load

        def load(*args, **kwargs):
            kwargs['use_cuda'] = backend == 'cuda'
            return original_load(*args, **kwargs)

        with patch.object(PiperVoice, 'load', staticmethod(load)):
            monitor = SampleMonitor(process, uuid)
            with monitor:
                start = time.perf_counter()
                start_cpu = time.process_time()
                engine = PiperEngine(spec)
                report['load_s'] = time.perf_counter() - start
                report['load_cpu_s'] = time.process_time() - start_cpu
                try:
                    if len(sessions) != 1:
                        raise PiperError('expected_one_onnx_session')
                    report['providers'] = sessions[0].get_providers()
                    report['loaded_rss_mib'] = process.memory_info().rss / 1048576
                    report['loaded_gpu'] = gpu_memory(uuid)
                    settings = TtsSettings(spec.voice_id)
                    for i, text in enumerate(TEXTS + (TEXTS[0],), 1):
                        start, start_cpu = time.perf_counter(), time.process_time()
                        audio = engine.synthesize(text, settings)
                        row = metrics(time.perf_counter()-start, time.process_time()-start_cpu,
                                      audio.seconds, cores)
                        filename = f'{spec.voice_id}_{backend}_{i}.wav'
                        (output / filename).write_bytes(audio.wav_bytes())
                        row.update(text=text, file=filename, sample_rate=audio.rate,
                                   rss_mib=process.memory_info().rss/1048576)
                        report['jobs'].append(row)
                        provider_check(sessions[0].get_providers(), backend)
                    report['model_loads_during_timing'] = len(sessions)
                finally:
                    engine.close()
                    sessions.clear()
                # Separate profiled inference; don't include profiling overhead
                # in the reported load and synthesis timing measurements.
                import gc
                gc.collect()
                profiling = True
                probe = PiperEngine(spec)
                try:
                    if len(sessions) != 1:
                        raise PiperError('profiling_session_not_captured')
                    probe.synthesize(TEXTS[0], TtsSettings(spec.voice_id))
                    provider_check(sessions[0].get_providers(), backend)
                    profile = Path(sessions[0].end_profiling())
                    report['executed_nodes_by_provider'] = profile_counts(
                        json.loads(profile.read_text(encoding='utf-8')), backend)
                    report['profile'] = profile.name
                finally:
                    probe.close()
                    sessions.clear()
            report['baseline_rss_mib'] = monitor.samples[0]['rss_mib']
            report['peak_sampled_rss_mib'] = max(s['rss_mib'] for s in monitor.samples)
            report['gpu_baseline'] = monitor.samples[0]['gpu']
            vals = [s['gpu']['used_mib'] for s in monitor.samples if s['gpu'] is not None]
            report['peak_sampled_device_used_mib'] = max(vals) if vals else None
            report['samples'] = monitor.samples
    report['status'] = 'pass'
    return report


def main():
    if len(sys.argv) != 6:
        raise SystemExit('usage: piper_practice.py MANIFEST VOICE BACKEND OUTPUT GPU_UUID_OR_NONE')
    manifest, voice, backend, output, uuid = sys.argv[1:]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report_path = output / 'measurements.json'
    try:
        expected_provider(backend)
        data = json.loads(Path(manifest).read_text(encoding='utf-8-sig'))
        spec = PiperModel(**data['voices'][voice])
        if voice != spec.voice_id or voice not in VOICE_SOURCES:
            raise ValueError('wrong_voice')
        report = run(spec, backend, output, None if uuid == 'none' else uuid)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        return 0
    except Exception as exc:
        report_path.write_text(json.dumps({'status':'fail', 'voice_id':voice,
            'backend':backend, 'error':type(exc).__name__ + ': ' + str(exc)}, indent=2), encoding='utf-8')
        raise


if __name__ == '__main__':
    raise SystemExit(main())
