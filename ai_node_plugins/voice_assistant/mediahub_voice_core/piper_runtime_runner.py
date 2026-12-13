"""Private Piper child: sequential messages and one private PCM output file."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core.piper_tts import PiperEngine, PiperModel, TtsSettings, checked_text


def serve(source, sink, output, factory=PiperEngine):
    engine = None
    last = 0
    try:
        while True:
            line = source.readline(16385)
            if not line or len(line) > 16384 or not line.endswith(b'\n'):
                return
            try:
                req = json.loads(line)
                seq = req['id']
                if type(seq) is not int or seq != last + 1:
                    return
                last = seq
                op = req['op']
                if op == 'load' and engine is None and set(req) == {'id', 'op', 'model'}:
                    spec = PiperModel(**req['model'])
                    spec.verify()
                    with redirect_stdout(sys.stderr):
                        engine = factory(spec)
                    response = {'id': seq, 'ok': True}
                elif op == 'synthesize' and engine is not None and set(req) == {'id', 'op', 'text', 'settings'}:
                    settings = TtsSettings(**req['settings'])
                    text = checked_text(req['text'])
                    if settings.voice_id != spec.voice_id:
                        return
                    with redirect_stdout(sys.stderr):
                        audio = engine.synthesize(text, settings)
                    # No path from job/message: parent provides one private output.
                    with output.open('xb') as f:
                        f.write(audio.pcm)
                    response = {'id': seq, 'ok': True, 'rate': audio.rate, 'bytes': len(audio.pcm)}
                else:
                    return
                sink.write(json.dumps(response, allow_nan=False).encode() + b'\n')
                sink.flush()
            except Exception:
                return
    finally:
        if engine is not None:
            engine.close()


def main():
    if len(sys.argv) != 4 or sys.version_info[:3] != (3, 12, 10) or sys.maxsize <= 2**32:
        return 2
    if (Path(sys.base_prefix).resolve() != Path(sys.argv[1]).resolve()
            or Path(sys.prefix).resolve() != Path(sys.argv[2]).resolve()
            or sys.prefix == sys.base_prefix):
        return 2
    output = Path(sys.argv[3])
    if not output.is_absolute() or output.name != 'audio.pcm' or not output.parent.is_dir():
        return 2
    serve(sys.stdin.buffer, sys.stdout.buffer, output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
