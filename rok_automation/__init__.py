"""Rise of Kingdoms desktop automation."""

import os

# Set this before NumPy loads so OpenBLAS reserves one workspace per process.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

__version__ = "0.1.0"
