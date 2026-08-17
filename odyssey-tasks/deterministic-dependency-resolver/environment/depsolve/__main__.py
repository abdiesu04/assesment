"""Command line entry point: python3 -m depsolve {solve|match} FILE

The argument handling below is the contract from SPEC.md section 8. Both
commands are unimplemented; implementing them is the task.
"""

import sys

USAGE = "usage: python3 -m depsolve {solve|match} FILE\n"


def solve(path):
    """Print the canonical solution of the instance at ``path``, or a refutation.

    See SPEC.md sections 4 to 7.
    """
    raise NotImplementedError("depsolve solve")


def match(path):
    """Answer the semantics queries in the document at ``path``.

    See SPEC.md sections 2, 3 and 8.2.
    """
    raise NotImplementedError("depsolve match")


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(USAGE)
        return 2
    command, path = argv[1], argv[2]
    if command == "solve":
        solve(path)
        return 0
    if command == "match":
        match(path)
        return 0
    sys.stderr.write(USAGE)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except NotImplementedError as exc:
        sys.stderr.write("depsolve: %s is not implemented\n" % (exc,))
        sys.exit(70)
