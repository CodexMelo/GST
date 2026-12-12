# -*- mode: python ; coding: utf-8 -*-
# Uso: pyinstaller --noconfirm GST.spec   (gera dist/GST/GST.exe — modo pasta)
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [('config.json', '.')]
binaries = []
hiddenimports = ['soundcard', 'pynput.keyboard._win32', 'pynput.mouse._win32']
# faster_whisper precisa do silero_vad.onnx (dados) e ctranslate2/onnxruntime precisam das DLLs
for pkg in ('faster_whisper', 'ctranslate2', 'onnxruntime', 'tokenizers'):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
# o transformers carrega modelos de forma preguiçosa; o NLLB usa a arquitetura m2m_100
hiddenimports += collect_submodules('transformers.models.m2m_100')
hiddenimports += collect_submodules('transformers.models.nllb')

a = Analysis(['run.py'], pathex=[], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, hookspath=[], runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='GST',
          debug=False, strip=False, upx=False, console=False)  # upx corrompe DLLs do torch/ctranslate2
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='GST')
