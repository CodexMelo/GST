# Game Subtitle Translator (GST)

Criado por **Yggdrasi_Melo**.

Aplicativo desktop para capturar o áudio de jogos no Windows, reconhecer diálogos,
traduzir automaticamente para português brasileiro e exibir legendas em tempo real
sobre a tela do jogo. Funciona 100% offline após o download dos modelos.

## Requisitos

- Windows 10/11 **ou Linux** (X11 recomendado; Wayland pode limitar overlay)
- Python 3.11 a 3.13 (3.14+ não suportado: onnxruntime sem wheels)
- (Opcional) GPU NVIDIA com CUDA para aceleração
- Linux: PulseAudio ou PipeWire ativo (para captura de loopback)

## Instalação

### Windows
1. Clone/baixe o projeto.
2. Execute `install.bat` (ou `py -3.12 -m pip install -r requirements.txt`).
3. (Opcional) Configure `config.json`.

### Linux
1. Instale dependências do sistema: `sudo apt install pulseaudio-utils python3-dev` (ou pipewire).
2. `python3.12 -m pip install -r requirements.txt`.
3. Execute `python run.py`.

## Execução

- Execute `run.bat` ou `python run.py`.

## Gerar executável (.exe)

```bat
pip install pyinstaller
pyinstaller --noconfirm GST.spec
```

O executável será gerado em `dist/GST/` (modo pasta). No executável, a configuração fica em `~/.gst/config.json` e o log em `~/.gst/gst.log`.

## Módulos

- `audio_capture`: captura de áudio (loopback WASAPI via soundcard).
- `speech_recognition`: Faster-Whisper.
- `translation`: NLLB (transformers).
- `subtitle_engine`: gerenciamento de legendas.
- `overlay`: janela transparente sempre no topo.
- `hardware`: detecção de CPU/GPU/RAM.
- `settings`: configurações JSON.
- `database`: histórico SQLite.
- `interface`: interface PySide6 (com ícone na bandeja: mostrar, overlay, iniciar/parar, sair).
- `hotkeys`: atalhos globais via `pynput` (funcionam com o jogo em foco; sem `pynput` valem só com a janela do GST em foco).

## Limitações técnicas

- Captura de áudio utiliza loopback do dispositivo de saída selecionado (WASAPI via soundcard). É necessário selecionar o dispositivo usado pelo jogo.
- Em jogos em tela cheia exclusiva (exclusive fullscreen), overlays externos podem não aparecer; use modo janela ou janela sem bordas. O overlay não utiliza injeção de DLL nem alteração de memória.
- O reconhecimento/tradução dependem de modelos baixados na primeira execução (internet necessária apenas para download).
- Idiomas suportados dependem do modelo Whisper e do modelo NLLB.
- Latência típica: 2-4 segundos. Música/efeitos constantes do jogo podem impedir a detecção de silêncio; nesse caso a fala é cortada por `max_seconds` (ajuste `silence_rms` em `config.json`).
- Logs em `~/.gst/gst.log`.

## Testes

```bat
python -m pytest
```

## Apoie o projeto (doação voluntária)

O GST é e continuará gratuito. Se ele te ajudou e você quiser apoiar o
desenvolvimento, qualquer valor é bem-vindo — mas não é obrigatório.

- **Pix:** `vmsmelo100@gmail.com` (ou o QR code em `decky-gst/pix-qrcode.png`; também aparece no plugin, em Ajuda → "Apoiar o GST")
- **PayPal:** `melovnicius31@gmail.com`
