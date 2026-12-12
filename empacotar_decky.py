"""Gera um zip limpo do plugin Decky (sem node_modules, src, caches).

Uso:  python empacotar_decky.py
Saida: decky-gst-release.zip  (pasta interna "gst/", formato aceito pelo Decky Loader)
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "decky-gst")
OUT = os.path.join(ROOT, "decky-gst-release.zip")
TOP = "gst"  # mesmo nome do plugin.json

# O que o Decky precisa no aparelho
INCLUDE = ["plugin.json", "package.json", "main.py", "worker.py",
           "dist", "gst", "python3.11-portable.tar.gz", "LICENSE", "README.md"]
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_EXT = {".pyc", ".map"}
REQUIRED = ["plugin.json", "package.json", "main.py", "dist/index.js"]


def main():
    missing = [r for r in REQUIRED if not os.path.exists(os.path.join(SRC, r))]
    if missing:
        sys.exit("Faltando: %s (rode 'pnpm build' / 'npm run build' em decky-gst)" % missing)

    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUDE:
            path = os.path.join(SRC, item)
            if not os.path.exists(path):
                continue
            if os.path.isfile(path):
                files = [path]
            else:
                files = []
                for d, dirs, fs in os.walk(path):
                    dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
                    files += [os.path.join(d, f) for f in fs]
            for f in files:
                if os.path.splitext(f)[1] in SKIP_EXT:
                    continue
                rel = os.path.relpath(f, SRC).replace("\\", "/")
                # .tar.gz ja e comprimido: guardar sem recomprimir
                comp = zipfile.ZIP_STORED if f.endswith(".gz") else zipfile.ZIP_DEFLATED
                info = zipfile.ZipInfo.from_file(f, TOP + "/" + rel)
                info.compress_type = comp
                info.external_attr = (0o755 if f.endswith(".py") else 0o644) << 16
                with open(f, "rb") as fh:
                    z.writestr(info, fh.read())
                count += 1
    print("OK: %s  (%d arquivos, %.0f MB)" % (OUT, count, os.path.getsize(OUT) / 1e6))


if __name__ == "__main__":
    main()
