import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ORACLE = Path(__file__).resolve().parents[1]
ROOT = ORACLE.parent
sys.path.insert(0, str(ORACLE))


def run_generate(*args, check=True):
    return subprocess.run([sys.executable, "-B", str(ORACLE / "generate.py"), *map(str, args)],
                          capture_output=True, check=check)
