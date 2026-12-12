import argparse
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    """
    Run the ``spyc`` command.

    :param argv: The arguments, without the program name. Defaults to ``sys.argv[1:]``.
    :return: The exit status.
    """
    parser = argparse.ArgumentParser(prog='spyc', description='More than Python, less than C.')
    parser.add_argument('--version', action='version', version=f'%(prog)s {version("rc-spyc")}')
    parser.parse_args(argv)
    parser.print_help()
    return 0
