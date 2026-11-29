"""Scalar cube operations shared by the CLI and the Qt analysis worker."""
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from .cubeio import Cube, convert_units, read_cube, same_grid, stats, write_cube

OPERATIONS = ('square', 'scale', 'add', 'subtract', 'bohr-to-angstrom', 'angstrom-to-bohr', 'rdg')


def transform(path, output, operation, other=None, factor=1.0, field=1, other_field=1):
    source, destination = Path(path).resolve(), Path(output).resolve()
    if operation not in OPERATIONS:
        raise ValueError(f'Unknown cube operation: {operation}')
    inputs = {source}
    if other:
        inputs.add(Path(other).resolve())
    if destination in inputs:
        raise ValueError('Choose an output different from every input cube')
    cube = read_cube(source, field)
    if operation in ('bohr-to-angstrom', 'angstrom-to-bohr'):
        result = convert_units(cube, 'angstrom' if operation == 'bohr-to-angstrom' else 'bohr')
    else:
        if operation in ('add', 'subtract', 'rdg'):
            if not other:
                raise ValueError('Select a second cube for this operation')
            right = read_cube(other, other_field)
            if not same_grid(cube, right):
                raise ValueError('Cube grids, units, origins or atom counts differ')
        if operation == 'square':
            values = [v*v for v in cube.values]
        elif operation == 'scale':
            if not math.isfinite(factor):
                raise ValueError('Scale factor must be finite')
            values = [v*factor for v in cube.values]
        elif operation == 'add':
            values = [a+b for a,b in zip(cube.values, right.values)]
        elif operation == 'subtract':
            values = [a-b for a,b in zip(cube.values, right.values)]
        else:
            if any(v == 0 for v in right.values):
                raise ValueError('RDG is undefined at zero density; the second cube must contain density')
            values = [0.16162045967399552*a/abs(b)**(4/3) for a,b in zip(cube.values, right.values)]
        if not all(math.isfinite(v) for v in values):
            raise ValueError('Cube operation produced a nonfinite value')
        result = Cube(cube.comments, cube.natoms, cube.origin, cube.axes, cube.atoms, values)
    result.comments = [f'GPView {operation}', cube.comments[1]]
    # Commit the output only after all inputs and values have been checked.
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, suffix='.cub', delete=False) as stream:
            temporary = Path(stream.name)
        write_cube(temporary, result)
        temporary.replace(destination)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    return {'output': str(destination), 'operation': operation, **stats(result.values)}
