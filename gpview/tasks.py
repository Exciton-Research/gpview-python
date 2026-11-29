"""File-export workers for the desktop, without importing Qt."""
import argparse
import json
import math
from pathlib import Path
import signal
import sys
from tempfile import NamedTemporaryFile

KINDS = ('xyz', 'mulliken', 'trajectory-movie', 'trajectory-frames', 'images-movie')


def prepare_task(request):
    request = dict(request)
    kind = request.get('kind')
    if kind not in KINDS:
        raise ValueError('Choose a supported export')
    sources = request.get('paths', []) if kind == 'images-movie' else [request.get('path', '')]
    if not sources or any(not str(path).strip() or not Path(path).expanduser().is_file() for path in sources):
        raise ValueError('Select existing input files')
    sources = [str(Path(path).expanduser().resolve()) for path in sources]
    if not str(request.get('output', '')).strip():
        raise ValueError('Select an output location')
    output = Path(request['output']).expanduser().resolve()
    if str(output) in sources:
        raise ValueError('The export cannot replace an input file')
    if kind.endswith('movie'):
        if output.suffix.lower() not in ('.avi', '.mp4', '.ogv'):
            raise ValueError('Choose an .avi, .mp4 or .ogv output')
        fps = float(request.get('fps', 20))
        if not math.isfinite(fps) or not 0 < fps <= 1000:
            raise ValueError('Frame rate must be in (0, 1000]')
        request['fps'] = fps
        if request.get('quality', 'fine') not in ('coarse', 'medium', 'fine'):
            raise ValueError('Choose coarse, medium or fine movie quality')
    if kind == 'trajectory-frames' and output.exists() and not output.is_dir():
        raise ValueError('Choose a directory for the frame images')
    if kind != 'trajectory-frames' and output.is_dir():
        raise ValueError('Choose an output filename')
    if kind == 'mulliken' and Path(sources[0]).suffix.lower() not in ('.fch', '.fchk'):
        raise ValueError('Mulliken export requires a formatted checkpoint')
    request.update(output=str(output), paths=sources)
    if kind != 'images-movie':
        request['path'] = sources[0]
    return request


def run_task(request):
    request = prepare_task(request)
    kind, output = request['kind'], Path(request['output'])
    if kind == 'images-movie':
        from .movie import image_movie
        image_movie(output, request['paths'], fps=request.get('fps', 20), quality=request.get('quality', 'fine'))
    elif kind in ('xyz', 'mulliken'):
        temporary = None
        try:
            with NamedTemporaryFile(dir=output.parent, delete=False) as stream:
                temporary = Path(stream.name)
            if kind == 'xyz':
                from .structures import read_frames, write_xyz
                write_xyz(temporary, read_frames(request['path']))
            else:
                import numpy as np
                from .fchk_wfx import read_fchk
                charges = read_fchk(request['path'])['arrays'].get('mulliken charges')
                if charges is None:
                    raise ValueError('No Mulliken charges in this formatted checkpoint')
                np.savetxt(temporary, charges, fmt='%.12g')
            temporary.replace(output)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    else:
        from .scene import molecule_scene
        from .movie import write_movie
        options = request.get('view', {})
        scene = molecule_scene(request['path'], offscreen=True, **options)
        try:
            camera = request.get('camera')
            if camera:
                active = scene.renderers[0].GetActiveCamera()
                for name, value in camera.items():
                    if name not in ('Position', 'FocalPoint', 'ViewUp', 'ParallelScale', 'ParallelProjection', 'ViewAngle'):
                        raise ValueError('Unsupported camera setting')
                    getattr(active, 'Set'+name)(*value) if isinstance(value, list) else getattr(active, 'Set'+name)(value)
                scene.renderers[0].ResetCameraClippingRange()
            if request.get('axes'):
                scene.axes()
            if kind == 'trajectory-movie':
                write_movie(output, scene.images(), request.get('fps', 20), request.get('quality', 'fine'))
            else:
                output.mkdir(parents=True, exist_ok=True)
                for index, image in enumerate(scene.images(), 1):
                    destination = output/f'frame-{index:05}.png'
                    if str(destination.resolve()) in request['paths']:
                        raise ValueError('A frame output would replace an input')
                    temporary = None
                    try:
                        with NamedTemporaryFile(dir=output, suffix='.png', delete=False) as stream:
                            temporary = Path(stream.name)
                        image.save(temporary)
                        temporary.replace(destination)
                    finally:
                        if temporary:
                            temporary.unlink(missing_ok=True)
        finally:
            for widget in scene.widgets:
                widget.SetEnabled(0)
            scene.window.Finalize()
    return {'output': str(output), 'kind': kind}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path)
    args = parser.parse_args(argv)
    def interrupted(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    try:
        result = run_task(json.loads(args.request.read_text(encoding='utf-8')))
        print(json.dumps(result))
        return 0
    except KeyboardInterrupt:
        print('Export cancelled', file=sys.stderr)
        return 130
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
