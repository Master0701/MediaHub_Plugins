"""Explicit VA-003c offline benchmark. No installation or download from Python."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import time
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core.wake_runtime import IsolatedWakeWordScorer, STOCK_FILES, stock_model, runtime_paths
from mediahub_voice_core.wake_word import FRAME_BYTES, FRAME_SAMPLES, SAMPLE_RATE

THRESHOLDS = (0.25, 0.35, 0.5, 0.65, 0.8)
FIXTURES = {'positive_1.wav': True, 'positive_2.wav': True, 'positive_3.wav': True,
            'negative_1.wav': False, 'negative_2.wav': False, 'negative_3.wav': False,
            'negative_4.wav': False}
SOURCE = 'https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/'


def frames(path):
    with wave.open(str(path), 'rb') as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getcomptype()) != (1, 2, SAMPLE_RATE, 'NONE'):
            raise ValueError('Expected PCM16 mono 16 kHz WAV')
        if not 0 < wav.getnframes() <= 20 * SAMPLE_RATE:
            raise ValueError('Invalid fixture duration')
        while data := wav.readframes(FRAME_SAMPLES):
            yield data.ljust(FRAME_BYTES, b'\0')


def evaluate(cases, threshold):
    if not cases or not any(c['positive'] for c in cases) or not any(not c['positive'] for c in cases):
        raise ValueError('Positive and negative fixtures required')
    hits = sum(c['positive'] and c['peak_score'] >= threshold for c in cases)
    misses = sum(c['positive'] and c['peak_score'] < threshold for c in cases)
    false = sum(not c['positive'] and c['peak_score'] >= threshold for c in cases)
    rejects = sum(not c['positive'] and c['peak_score'] < threshold for c in cases)
    return {'threshold': threshold, 'hits': hits, 'misses': misses,
            'false_activations': false, 'correct_rejections': rejects,
            'synthetic_pass': misses == 0 and false == 0}


def load_spec(base, manifest):
    if manifest.get('license_accepted') is not True or manifest.get('license') != 'CC-BY-NC-SA-4.0':
        raise ValueError('Model license confirmation missing')
    assets = manifest['assets']
    if set(assets) != set(STOCK_FILES):
        raise ValueError('Unexpected assets')
    hashes = {}
    for name in STOCK_FILES:
        item = assets[name]
        if item['source'] != SOURCE + name:
            raise ValueError('Unexpected model source')
        digest = item.get('upstream_sha256')
        if digest and digest.lower() != item['sha256'].lower():
            raise ValueError('Upstream SHA256 mismatch')
        hashes[name] = item['sha256']
    spec = stock_model(runtime_paths(base)[2], hashes, license_accepted=True)
    spec.verify()
    return spec


def cpu_seconds(scorer):
    """Owned child CPU time (Windows); no system-wide CPU proxy."""
    if sys.platform != 'win32':
        return None
    from ctypes import wintypes
    proc = scorer._child._process
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    func = kernel.GetProcessTimes
    func.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    func.restype = wintypes.BOOL
    values = [wintypes.FILETIME() for _ in range(4)]
    if not func(wintypes.HANDLE(int(proc._handle)), *(ctypes.byref(v) for v in values)):
        return None
    return sum((v.dwHighDateTime << 32) + v.dwLowDateTime for v in values[2:]) / 10_000_000


def benchmark(base, folder, manifest, factory=IsolatedWakeWordScorer):
    spec = load_spec(base, manifest)
    start = time.perf_counter()
    scorer = factory(base, spec)
    report = {'backend': 'onnx-cpu', 'phrase': 'Hey Jarvis', 'model_load_seconds': time.perf_counter()-start,
              'model_assets': manifest['assets'], 'fixtures': [], 'real_microphone_verified': False}
    try:
        for name, positive in FIXTURES.items():
            # Clear preceding temporal context without unloading model. Use same child throughout.
            for _ in range(50):
                scorer.score(bytes(FRAME_BYTES))
            audio = list(frames(folder / name))
            audio += [bytes(FRAME_BYTES)] * 10
            before = cpu_seconds(scorer)
            start = time.perf_counter()
            scores = [scorer.score(frame) for frame in audio]
            elapsed = time.perf_counter()-start
            after = cpu_seconds(scorer)
            duration = len(audio)*0.08
            cpu = None if before is None or after is None else max(0, after-before)
            report['fixtures'].append({'file': name, 'positive': positive, 'peak_score': max(scores),
                'frames': len(scores), 'audio_seconds_including_tail': duration,
                'inference_wall_seconds': elapsed, 'mean_frame_ms': elapsed*1000/len(scores),
                'child_cpu_seconds': cpu, 'equivalent_one_core_percent_realtime': None if cpu is None else 100*cpu/duration,
                'first_hit_seconds': next(((i+1)*0.08 for i,s in enumerate(scores) if s>=0.5), None)})
        report['thresholds'] = [evaluate(report['fixtures'], t) for t in THRESHOLDS]
        report['inference_verified'] = True
        report['synthetic_pass_at_default'] = evaluate(report['fixtures'], 0.5)['synthetic_pass']
    finally:
        scorer.close()
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('base', type=Path)
    parser.add_argument('fixture_dir', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    result = benchmark(args.base, args.fixture_dir, manifest)
    with args.report.open('x', encoding='utf-8') as out:
        json.dump(result, out, indent=2, allow_nan=False)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result['synthetic_pass_at_default'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
