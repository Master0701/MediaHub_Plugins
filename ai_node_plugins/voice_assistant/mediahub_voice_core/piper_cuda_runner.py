"""Private CUDA child; explicit device and isolated DLL directories."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core.piper_runtime_runner import serve
from mediahub_voice_core.piper_tts import PiperEngine, PiperError


def main():
    if len(sys.argv) != 4 or sys.version_info[:3] != (3, 12, 10) or sys.maxsize <= 2**32:
        return 2
    if (Path(sys.base_prefix).resolve() != Path(sys.argv[1]).resolve()
            or Path(sys.prefix).resolve() != Path(sys.argv[2]).resolve()
            or sys.prefix == sys.base_prefix):
        return 2
    if not re.fullmatch(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',
                        os.environ.get('CUDA_VISIBLE_DEVICES', '')):
        return 2
    output = Path(sys.argv[3])
    if not output.is_absolute() or output.name != 'audio.pcm' or not output.parent.is_dir():
        return 2
    from importlib.metadata import distributions
    names = {str(d.metadata.get('Name', '')).lower().replace('_', '-') for d in distributions()}
    if 'onnxruntime-gpu' not in names or 'onnxruntime' in names:
        raise PiperError('onnxruntime_distribution_conflict')
    with ExitStack() as stack:
        site = Path(sys.prefix) / 'Lib' / 'site-packages'
        dirs = sorted({str(p.parent) for p in site.rglob('*.dll')
                       if p.relative_to(site).parts[0].lower().startswith('nvidia')})
        if os.name == 'nt':
            if not dirs:
                raise PiperError('isolated_nvidia_dlls_missing')
            os.environ['PATH'] = os.pathsep.join(dirs + [os.environ.get('PATH', '')])
            for d in dirs:
                stack.enter_context(os.add_dll_directory(d))
        import onnxruntime as ort
        if ort.__version__ != '1.20.0' or 'CUDAExecutionProvider' not in ort.get_available_providers():
            raise PiperError('cuda_runtime_unavailable')
        serve(sys.stdin.buffer, sys.stdout.buffer, output,
              lambda spec: PiperEngine(spec, use_cuda=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
