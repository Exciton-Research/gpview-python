"""Command-line entry points for interactive views and file exports."""
import argparse
from math import isfinite
from pathlib import Path


def build_parser():
    parser = argparse.ArgumentParser(prog="gpview-view", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def output(p):
        p.add_argument("-o", "--output", type=Path, help="output file (default: interactive window)")

    def playback(p):
        output(p)
        p.add_argument("--frame", type=int, default=1, help="one-based starting frame or still image")
        p.add_argument("--frames-dir", type=Path, help="write numbered PNGs of every frame")
        p.add_argument("--fps", type=float, default=20)
        p.add_argument("--quality", choices=("coarse", "medium", "fine"), default="fine")

    def window(p):
        p.add_argument("--size", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"), default=(900, 620))
        p.add_argument("--background", default="white", help="color name or #rrggbb")
        p.add_argument("--axes", action="store_true", help="show orientation marker")

    def legend(p):
        p.add_argument("--legend", action=argparse.BooleanOptionalAction, default=True)

    mol = commands.add_parser("molecule", help="view molecular geometry or animate a trajectory")
    mol.add_argument("paths", nargs="+", type=Path)
    mol.add_argument("--style", choices=("ball-stick", "liquorice", "vdw", "fast", "ribbon",
                                         "sphere-tube", "point-line"), default="ball-stick")
    mol.add_argument("--bonds", choices=("single", "multiple", "none"), default="single")
    mol.add_argument("--labels", action="store_true")
    mol.add_argument("--charges", action="store_true", help="show Mulliken charges from a Gaussian log")
    mol.add_argument("--vdw-overlay", action="store_true")
    mol.add_argument("--batch-dir", type=Path, help="write one image or movie per input")
    mol.add_argument("--batch-format", choices=("png", "avi", "mp4", "ogv"), default="png")
    playback(mol)
    window(mol)

    cube = commands.add_parser("cube", help="view one cube or a linked pair")
    cube.add_argument("path", type=Path)
    cube.add_argument("other", nargs="?", type=Path)
    cube.add_argument("--field", type=int, default=1, help="one-based field within the cube")
    cube.add_argument("--other-field", type=int, default=1)
    cube.add_argument("--load-par", type=Path)
    cube.add_argument("--save-par", type=Path)
    cube.add_argument("--count", type=int, help="number of evenly spaced isovalues")
    cube.add_argument("--iso", type=float, nargs=2, metavar=("LOW", "HIGH"))
    cube.add_argument("--scalar", type=float, nargs=2, metavar=("LOW", "HIGH"))
    cube.add_argument("--opacity", type=float)
    cube.add_argument("--wireframe", action=argparse.BooleanOptionalAction, default=None)
    cube.add_argument("--box", action=argparse.BooleanOptionalAction, default=None)
    cube.add_argument("--plane", nargs=6, type=float, metavar=("X", "Y", "Z", "NX", "NY", "NZ"),
                      help="draw isosurface intersections with a plane in angstrom coordinates")
    cube.add_argument("--bond-scale", type=float)
    cube.add_argument("--hydrogen-scale", type=float)
    window(cube)
    output(cube)

    matrix = commands.add_parser("matrix", help="plot matrix contours or a color map")
    matrix.add_argument("paths", nargs="+", type=Path)
    matrix.add_argument("--batch-dir", type=Path, help="render each matrix into this directory")
    matrix.add_argument("--mode", choices=("contour", "map"), default="contour")
    matrix.add_argument("--levels", type=int, default=10)
    matrix.add_argument("--flat", action="store_true", help="reshape a flat square matrix")
    matrix.add_argument("--xlabel", default="Electron")
    matrix.add_argument("--ylabel", default="Hole")
    matrix.add_argument("--swap-labels", action="store_true")
    matrix.add_argument("--colorbar", action=argparse.BooleanOptionalAction, default=True)
    matrix.add_argument("--axes", action=argparse.BooleanOptionalAction, default=True)
    matrix.add_argument("--outline", action="store_true")
    matrix.add_argument("--fontsize", type=float, default=12)
    matrix.add_argument("--ticksize", type=float, default=10)
    matrix.add_argument("--barsize", type=float, default=10)
    matrix.add_argument("--background", default="white")
    output(matrix)

    for name in ("dos", "spectrum"):
        p = commands.add_parser(name, help=f"plot {name} from an energy list or Gaussian output")
        p.add_argument("path", type=Path)
        p.add_argument("--kind", choices=("gaussian", "lorentzian"), default="gaussian")
        p.add_argument("--sigma", type=float, default=0.01)
        p.add_argument("--normalize", action="store_true")
        legend(p)
        output(p)

    opt = commands.add_parser("optimization", help="plot Gaussian SCF energy versus step")
    opt.add_argument("path", type=Path)
    output(opt)
    xyz = commands.add_parser("xyz", help="export Cartesian trajectory frames to XYZ")
    xyz.add_argument("path", type=Path)
    xyz.add_argument("-o", "--output", required=True, type=Path)

    kinds = ("pes", "population", "nact", "probability", "average", "bond")
    chart = commands.add_parser("chart", help="plot a single GPV-ESMD table or XYZ bond trace")
    chart.add_argument("kind", choices=kinds)
    chart.add_argument("path", type=Path)
    chart.add_argument("--channel", type=int, default=0, help="zero-based NACT entry or probability state")
    output(chart)
    namd = commands.add_parser("namd", help="browse a trajectory and synchronized dynamics charts")
    namd.add_argument("directory", type=Path)
    namd.add_argument("--geometry", type=Path, help="override default XYZ with an XYZ or Gaussian log")
    for kind in kinds[:-1]:
        namd.add_argument(f"--{kind}", type=Path, help=f"override default {kind} file")
    namd.add_argument("--coupling", type=int, default=0, help="zero-based row-major NACT entry")
    namd.add_argument("--state", type=int, default=0, help="zero-based probability state")
    namd.add_argument("--size", type=int, nargs=2, default=(1200, 760), metavar=("WIDTH", "HEIGHT"))
    playback(namd)
    for p in (chart, namd):
        p.add_argument("--dt", type=float, default=1, help="femtoseconds per simulation step")
        p.add_argument("--pair", type=int, nargs=2, default=(1, 2), help="one-based atom pair for bond length")
        legend(p)

    movie = commands.add_parser("movie", help="encode an ordered series of images as AVI, MP4 or OGV")
    movie.add_argument("paths", nargs="+", type=Path, help="images in playback order")
    movie.add_argument("-o", "--output", type=Path, required=True)
    movie.add_argument("--fps", type=float, default=20)
    movie.add_argument("--quality", choices=("coarse", "medium", "fine"), default="fine")
    return parser


def batch_outputs(paths, batch_dir, output, suffix):
    if not batch_dir:
        if len(paths) != 1:
            raise ValueError("multiple inputs require --batch-dir")
        return [(paths[0], output)]
    if output is not None:
        raise ValueError("choose one of --batch-dir and --output")
    destinations = [batch_dir / f"{p.stem}.{suffix}" for p in paths]
    if len(set(destinations)) != len(paths):
        raise ValueError("batch inputs must have distinct file stems")
    batch_dir.mkdir(exist_ok=True, parents=True)
    return list(zip(paths, destinations))


def finish_figure(fig, output):
    from matplotlib import pyplot as plt
    if output:
        try:
            fig.savefig(output)
        finally:
            plt.close(fig)
    else:
        plt.show()


def finish_playback(view, args, output):
    from .movie import write_movie
    view.select(args.frame-1)
    if output and output.suffix.lower() in (".avi", ".mp4", ".ogv"):
        write_movie(output, view.images(), args.fps, args.quality)
    elif output:
        view.image().save(output)
    if args.frames_dir:
        args.frames_dir.mkdir(exist_ok=True, parents=True)
        for i, image in enumerate(view.images(), 1):
            image.save(args.frames_dir / f"frame-{i:05}.png")
    if not output and not args.frames_dir:
        view.show(args.fps)


def run(args):
    mode = args.command
    if hasattr(args, "size") and min(args.size) < 1:
        raise ValueError("window dimensions must be positive")
    if hasattr(args, "fps") and (not isfinite(args.fps) or not 0 < args.fps <= 1000):
        raise ValueError("frame rate must be in (0, 1000]")
    if mode == "movie":
        from .movie import image_movie
        image_movie(args.output, args.paths, fps=args.fps, quality=args.quality)
        return
    if mode == "xyz":
        from .structures import read_frames, write_xyz
        write_xyz(args.output, read_frames(args.path))
        return

    if mode in ("cube", "molecule"):
        from matplotlib.colors import to_rgb
        from .scene import molecule_scene
        opts = dict(size=args.size, background=to_rgb(args.background))
        if mode == "cube":
            from .cubes import CubeSettings, cube_scene
            settings = CubeSettings.load(args.load_par) if args.load_par else CubeSettings()
            for key in vars(settings):
                if getattr(args, key) is not None:
                    setattr(settings, key, getattr(args, key))
            scene = cube_scene(args.path, args.other, settings=settings, offscreen=bool(args.output),
                               field=args.field, other_field=args.other_field, **opts)
            if args.axes:
                scene.axes()
            if args.save_par:
                settings.save(args.save_par, paired=bool(args.other))
            if args.output:
                scene.image().save(args.output)
            else:
                scene.show()
        else:
            if args.batch_dir and args.frames_dir:
                raise ValueError("choose one of --batch-dir and --frames-dir")
            for path, dest in batch_outputs(args.paths, args.batch_dir, args.output, args.batch_format):
                scene = molecule_scene(path, style=args.style, bond_mode=args.bonds, labels=args.labels,
                                       charges=args.charges, vdw_overlay=args.vdw_overlay,
                                       offscreen=bool(dest or args.frames_dir), **opts)
                if args.axes:
                    scene.axes()
                finish_playback(scene, args, dest)
        return

    if args.output or getattr(args, "batch_dir", None) or getattr(args, "frames_dir", None):
        import matplotlib
        matplotlib.use("Agg")
    from . import plots
    if mode == "matrix":
        options = {key: val for key, val in vars(args).items()
                   if key not in ("command", "paths", "output", "batch_dir")}
        for path, dest in batch_outputs(args.paths, args.batch_dir, args.output, "png"):
            finish_figure(plots.matrix_plot(path, **options), dest)
    elif mode in ("dos", "spectrum"):
        finish_figure(plots.spectrum_plot(args.path, spectrum=mode == "spectrum", sigma=args.sigma,
                                          kind=args.kind, normalize=args.normalize, legend=args.legend), args.output)
    elif mode == "optimization":
        finish_figure(plots.optimization_plot(args.path), args.output)
    elif mode == "chart":
        from .dynamics import series_plot
        finish_figure(series_plot(args.path, args.kind, dt=args.dt, channel=args.channel,
                                  pair=args.pair, legend=args.legend), args.output)
    elif mode == "namd":
        from .dynamics import Dynamics, FILES
        view = Dynamics(args.directory, geometry=args.geometry, paths={k: getattr(args, k) for k in FILES},
                        dt=args.dt, pair=args.pair, nact=args.coupling, state=args.state,
                        legend=args.legend, size=args.size)
        finish_playback(view, args, args.output)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
