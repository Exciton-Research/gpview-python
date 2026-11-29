"""Dispatch a bundled desktop and its Python analysis subprocesses."""
from pathlib import Path
import sys


def analysis_command(arguments):
    """Use the bundled application when there is no external Python interpreter."""
    executable = Path(sys.executable)
    if getattr(sys, 'frozen', False):
        worker = executable.with_name('GPView-worker.exe')
        if sys.platform == 'win32' and worker.is_file():
            executable = worker
        return [str(executable), '--analysis-worker', *arguments]
    if executable.name.lower() == 'pythonw.exe':
        executable = executable.with_name('python.exe')
    return [str(executable), '-m', 'gpview', 'analyze', *arguments]


def main(arguments=None):
    arguments = list(sys.argv[1:] if arguments is None else arguments)
    if arguments and arguments[0] == '--task-worker':
        from .tasks import main as task
        return task(arguments[1:])
    if arguments and arguments[0] == '--analysis-worker':
        from .analysis import main as analyze
        analyze(arguments[1:])
        return 0
    if arguments == ['--version']:
        from importlib.metadata import version
        print('GPView Python ' + version('gpview'))
        return 0
    from .desktop import main as desktop
    return desktop(arguments)


def task_command(request):
    command = analysis_command([])
    if '--analysis-worker' in command:
        return [*command[:-1], '--task-worker', str(request)]
    return [command[0], '-m', 'gpview.tasks', str(request)]
