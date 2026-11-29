"""Python analysis plans shared by the Qt workbench and local checks."""
from pathlib import Path
from .fchk_wfx import read_fchk

COMMAND_OPTIONS = {
    'fchk-to-wfx': ('unrestricted',),
    'grid': ('job', 'quality', 'orbital', 'method'),
    'no': ('overlap', 'mode', 'nstates'),
    'ndo': ('overlap', 'mode', 'nstates'),
    'nto': ('overlap', 'source', 'x_plus_y', 'x_minus_y', 'nstates', 'nfc', 'nfv', 'noa', 'nva', 'nob', 'nvb'),
    'bond-order': ('overlap', 'kind', 'alpha', 'beta'),
    'transition': ('overlap', 'matrix', 'mode', 'heavy'),
    'rwf': ('record', 'nbasis', 'nstates', 'mseek', 'noa', 'nva', 'nob', 'nvb'),
    'cube': ('operation', 'other', 'factor', 'field', 'other_field'),
}
DIRECTORY_OUTPUTS = {'no', 'ndo', 'nto', 'rwf'}
PATH_OPTIONS = {'overlap', 'matrix', 'x_plus_y', 'x_minus_y', 'alpha', 'beta', 'other'}


def _arguments(command, source, output, options):
    args = [command, str(source), '-o', str(output)]
    for name in COMMAND_OPTIONS[command]:
        value = options.get(name)
        if value is None or value == '':
            continue
        flag = '--' + name.replace('_', '-')
        if isinstance(value, bool):
            if value:
                args.append(flag)
        else:
            args += [flag, str(value)]
    return args


def validate_inputs(command, source, output, options=None):
    """Validate inexpensive input requirements without parsing a wavefunction."""
    if command not in COMMAND_OPTIONS:
        raise ValueError(f'Unknown analysis: {command}')
    if not str(source).strip() or not str(output).strip():
        raise ValueError('Select both an input file and an output location')
    source = Path(source).expanduser().resolve()
    output = Path(output).expanduser().resolve()
    options = dict(options or {})
    if not source.is_file():
        raise ValueError(f'Input file does not exist: {source}')
    inputs = {source}
    for name in PATH_OPTIONS.intersection(COMMAND_OPTIONS[command]):
        if options.get(name):
            path = Path(options[name]).expanduser().resolve()
            if not path.is_file():
                raise ValueError(f'{name.replace("_", " ")} file does not exist: {path}')
            options[name] = str(path)
            inputs.add(path)
    if output in inputs:
        raise ValueError('Choose an output different from every input file')
    if command in ('no', 'ndo', 'bond-order') and not options.get('overlap'):
        raise ValueError('Select an AO overlap matrix for this analysis')
    if command == 'transition' and not options.get('matrix'):
        raise ValueError('Select a transition-density matrix')
    if command == 'nto':
        if options.get('source', 'cis') == 'cis':
            if not options.get('x_plus_y') or not options.get('x_minus_y'):
                raise ValueError('CIS NTOs need both X+Y and X−Y files')
        elif options.get('source') != 'energies' and not options.get('overlap'):
            raise ValueError('AO transition-density NTOs need an overlap matrix')
    if command == 'grid' and output.suffix.lower() not in ('.cub', '.cube'):
        raise ValueError('Choose a .cub or .cube output for the grid')
    if command == 'cube':
        if output.suffix.lower() not in ('.cub', '.cube'):
            raise ValueError('Choose a .cub or .cube output')
        if options.get('operation') in ('add', 'subtract', 'rdg') and not options.get('other'):
            raise ValueError('Select the second cube; for RDG it must contain density')
    if command in DIRECTORY_OUTPUTS and output.exists() and not output.is_dir():
        raise ValueError('This analysis needs an output directory')
    return source, output, options, inputs


def analysis_plan(command, source, output, options=None):
    """Build Python CLI stages without writing files or invoking a calculation."""
    source, output, options, inputs = validate_inputs(command, source, output, options)
    if command == 'grid' and source.suffix.lower() in ('.fchk', '.fch'):
        converted = output.with_name(output.stem + '.source.wfx')
        if converted in inputs:
            raise ValueError('The intermediate WFX would overwrite an input')
        parsed = read_fchk(source)
        unrestricted = 'beta mo coefficients' in parsed['arrays']
        return [_arguments('fchk-to-wfx', source, converted, {'unrestricted': unrestricted}),
                _arguments(command, converted, output, options)]
    return [_arguments(command, source, output, options)]
