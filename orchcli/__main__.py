"""Allow running ORCHCLI via ``python -m orchcli``."""

import sys

from orchcli.cli.main import main

if __name__ == "__main__":
    sys.exit(main())
