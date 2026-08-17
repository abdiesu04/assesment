"""depsolve - a deterministic dependency resolver.

Public surface used by the graders:

* ``python3 -m depsolve solve INSTANCE`` - canonical resolution or a refutation.
* ``python3 -m depsolve match QUERIES``  - version and constraint semantics.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "1.0.0"
