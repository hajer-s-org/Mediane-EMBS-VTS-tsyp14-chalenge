"""Checks run before the server starts, so a teammate gets one clear message instead of a traceback.

Light on purpose: no numpy / scikit-learn import here (run.py calls it before loading anything).
"""
import os
import socket
from importlib import metadata

from pipeline import HOWTO

# the versions the 4 models were saved with on Colab: a pickled model only loads reliably with them
PINNED = {"scikit-learn": "1.6.1", "lightgbm": "4.6.0"}


def version_problems():
    """One message per pinned package whose installed version is wrong or missing ([] when all good)."""
    out = []
    for pkg, want in PINNED.items():
        try:
            have = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            have = None
        if have != want:
            out.append(f"{pkg} {have} is installed, the models need {pkg}=={want}" if have
                       else f"{pkg} is not installed (the models need {pkg}=={want})")
    return out


def version_message(problems):
    return ("\n".join(f"  - {p}" for p in problems)
            + "\nFix: activate this folder's virtual environment (.venv), then run\n"
              "       pip install -r requirements.txt\n"
              f"     ({HOWTO}, step 3 and 'Troubleshooting').")


def port_in_use(host, port):
    """True when another program already listens on (host, port), or the port is blocked."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name != "nt":           # on Windows this option would let us steal a port that is in use
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return False
    except OSError:
        return True
    finally:
        s.close()
