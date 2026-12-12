"""Script de inicialização do GST."""
import os
import sys

if sys.version_info < (3, 11) or sys.version_info >= (3, 14):
    print("GST requer Python 3.11 a 3.13 (versao atual: %s)." % sys.version.split()[0])
    print("Python 3.14+ nao e suportado porque onnxruntime nao possui wheels.")
    sys.exit(1)

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

if __name__ == "__main__":
    from gst.main import main
    sys.exit(main())
