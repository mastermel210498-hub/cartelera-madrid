import os
import subprocess
import sys
from pathlib import Path


def test_cli_solo_datos_no_carga_la_web():
    """XOBAC corre `cartelera --solo-datos`: no debe importar sitio (Jinja2, Pillow, fontTools)."""
    codigo = ("import sys, cartelera.cli; "
              "print(any(m in sys.modules for m in ('cartelera.sitio', 'jinja2', 'PIL', 'fontTools')))")
    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": src + os.pathsep + os.environ.get("PYTHONPATH", "")}
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True, env=env)
    assert r.stdout.strip() == "False"
