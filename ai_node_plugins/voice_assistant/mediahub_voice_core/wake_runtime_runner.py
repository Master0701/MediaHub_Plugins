"""Private JSON-lines child. Only the parent sends trusted model metadata."""
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

# -I ignores PYTHONPATH; explicitly load the adjacent trusted core.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core.wake_word import ModelAsset, WakeModel, OpenWakeWordScorer, checked_score


def serve(source, sink, factory=OpenWakeWordScorer):
    scorer = None
    last = 0
    try:
        while True:
            line = source.readline(16385)
            if not line:
                return
            if len(line) > 16384 or not line.endswith(b'\n'):
                return
            try:
                req = json.loads(line)
                seq = req['id']
                if type(seq) is not int or seq != last + 1:
                    return
                last = seq
                op = req['op']
                if op == 'load' and scorer is None and set(req) == {'id','op','model'}:
                    model = dict(req['model'])
                    for key in ('classifier', 'melspectrogram', 'embedding'):
                        model[key] = ModelAsset(**model[key])
                    spec = WakeModel(**model)
                    spec.verify()
                    with redirect_stdout(sys.stderr):
                        scorer = factory(spec)
                    response = {'id': seq, 'ok': True}
                elif op == 'reset' and scorer is not None and set(req) == {'id','op'}:
                    with redirect_stdout(sys.stderr):
                        scorer.reset()
                    response = {'id': seq, 'ok': True}
                elif op == 'score' and scorer is not None and set(req) == {'id','op','pcm'}:
                    pcm = base64.b64decode(req['pcm'], validate=True)
                    from mediahub_voice_core.wake_word import validate_frame
                    validate_frame(pcm)
                    with redirect_stdout(sys.stderr):
                        score = checked_score(scorer.score(pcm))
                    response = {'id': seq, 'ok': True, 'score': score}
                else:
                    return
                sink.write(json.dumps(response, allow_nan=False).encode() + b'\n')
                sink.flush()
            except Exception:
                return  # no raw exception, paths or audio returned
    finally:
        if scorer is not None:
            scorer.close()


def main():
    if len(sys.argv) != 3 or sys.version_info[:3] != (3,12,10) or sys.maxsize <= 2**32:
        return 2
    if (Path(sys.base_prefix).resolve() != Path(sys.argv[1]).resolve()
            or Path(sys.prefix).resolve() != Path(sys.argv[2]).resolve()
            or sys.prefix == sys.base_prefix):
        return 2
    serve(sys.stdin.buffer, sys.stdout.buffer)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
