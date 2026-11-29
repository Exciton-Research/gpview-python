"""Wavefunction analysis command-line interface."""
import argparse
import json
import numpy as np

from . import fchk_wfx as orbitals
from .density import bond_orders, transition_matrix
from .rwf import extract_record
from .wfx_eval import wfx_cube


def parser():
    p = argparse.ArgumentParser(prog="gpview-analyze", description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("fchk-to-wfx", "no", "ndo", "nto", "grid", "bond-order", "transition", "rwf", 'cube'):
        c = commands.add_parser(name)
        c.add_argument("path", help="FCHK, WFX or text rwfdump input")
        c.add_argument("-o", "--output", required=True)
        if name == 'cube':
            from .cubeops import OPERATIONS
            c.add_argument('--operation', choices=OPERATIONS, default='square')
            c.add_argument('--other')
            c.add_argument('--factor', type=float, default=1.0)
            c.add_argument('--field', type=int, default=1)
            c.add_argument('--other-field', type=int, default=1)
        if name in ("no", "ndo", "nto", "bond-order", "transition"):
            c.add_argument("--overlap")
        if name in ("no", "ndo"):
            c.add_argument("--mode", choices=("ci", "rho", "unrestricted"), default="ci")
            c.add_argument("--nstates", type=int, default=1)
        if name == "fchk-to-wfx":
            c.add_argument("--unrestricted", action="store_true")
        if name == "nto":
            c.add_argument("--source", choices=("cis", "tdm", "unrestricted", "energies"), default="cis")
            c.add_argument("--x-plus-y")
            c.add_argument("--x-minus-y")
        if name in ("nto", "rwf"):
            for key in ("nfc", "nfv", "noa", "nva", "nob", "nvb"):
                c.add_argument("--"+key, type=int, default=0)
            c.add_argument("--nstates", type=int, default=1)
        if name == "rwf":
            c.add_argument("--record", type=int, required=True)
            c.add_argument("--nbasis", type=int, required=True)
            c.add_argument("--mseek", type=int, default=0)
        if name == "grid":
            c.add_argument("--job", default="density", help="orbital, density, gradient-norm, laplacian, hole-full, particle-full, transition-full, attachment, detachment; spin variants use -alpha/-beta/-total/-spin")
            c.add_argument("--quality", choices=(0, 1, 2), type=int, default=2)
            c.add_argument("--orbital", type=int, default=1)
            c.add_argument("--method", choices=("SCF", "CI"), default="SCF")
            c.add_argument("--engine", choices=("numpy", "scalar"), default="numpy",
                           help="batched NumPy evaluation or the scalar reference implementation")
            c.add_argument("--batch-size", type=int, default=1024, help="maximum voxels per NumPy batch")
        if name == "bond-order":
            c.add_argument("--kind", choices=("mayer", "wiberg", "mulliken"), default="mayer")
            c.add_argument("--alpha")
            c.add_argument("--beta")
        if name == "transition":
            c.add_argument("--matrix", required=True)
            c.add_argument("--mode", choices=("charge-transfer", "sctnm", "square", "rms", "absolute", "diagonal"), default="charge-transfer")
            c.add_argument("--heavy", action="store_true")
    return p


def run(a):
    if a.command == 'cube':
        from .cubeops import transform
        return transform(a.path, a.output, a.operation, a.other, a.factor, a.field, a.other_field)
    if hasattr(a, "nstates") and a.nstates < 1:
        raise ValueError("nstates must be positive")
    if a.command in ("no", "ndo", "bond-order") and not a.overlap:
        raise ValueError("--overlap is required")
    if a.command == "fchk-to-wfx":
        return orbitals.fchk_to_wfx(a.path, a.output, a.unrestricted)
    if a.command in ("no", "ndo"):
        convert = orbitals.natural_orbitals if a.command == "no" else orbitals.natural_difference_orbitals
        return convert(a.path, a.overlap, a.output, a.mode, a.nstates)
    if a.command == "nto":
        if a.source == "energies":
            return orbitals.nto_from_energies(a.path, a.output)
        if a.source == "cis":
            if not a.x_plus_y or not a.x_minus_y:
                raise ValueError("CIS NTOs require --x-plus-y and --x-minus-y")
            return orbitals.natural_transition_cis(a.path, a.x_plus_y, a.x_minus_y, a.output,
                                                  a.nfc, a.nfv, a.noa, a.nva)
        if not a.overlap:
            raise ValueError("AO transition-density NTOs require --overlap")
        if a.source == "tdm":
            return orbitals.natural_transition_tdm(a.path, a.overlap, a.output, a.nstates,
                                                  a.nfc, a.nfv, a.noa, a.nva)
        return orbitals.natural_transition_unrestricted(a.path, a.overlap, a.output, a.nstates,
                                                        a.nfc, a.nfv, a.noa, a.nva, a.nob, a.nvb)
    if a.command == "grid":
        return wfx_cube(a.path, a.output, a.job, a.quality, a.orbital, a.method,
                        engine=a.engine, batch_size=a.batch_size)
    if a.command == "rwf":
        return extract_record(a.path, a.output, a.record, a.nbasis, a.nstates,
                              a.mseek, a.noa, a.nob, a.nva, a.nvb)
    if a.command == "bond-order":
        result = bond_orders(a.path, a.overlap, a.kind, a.alpha, a.beta)
    else:
        result = transition_matrix(a.path, a.matrix, a.overlap, a.mode, a.heavy)
    np.savetxt(a.output, result, fmt="%.16e")
    return {"output": a.output, "shape": list(result.shape), "sum": float(result.sum())}


def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    try:
        print(json.dumps(run(a), indent=2))
    except (ValueError, OSError, np.linalg.LinAlgError) as exc:
        p.exit(1, f"{p.prog}: {exc}\n")


if __name__ == "__main__":
    main()
