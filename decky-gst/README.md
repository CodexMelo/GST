# GST – Game Subtitle Translator (plugin Decky para Steam Deck)

Criado por **Yggdrasi_Melo**.

Captura o áudio do jogo (Whisper) e/ou o texto da tela (OCR), traduz offline
(NLLB-200 via ctranslate2) e mostra a legenda por cima do jogo no modo jogo
(gamescope). Tudo roda no próprio Deck, sem internet depois do primeiro download
dos modelos.

## Instalar no Deck

1. Decky Loader → Configurações → ative o *Modo desenvolvedor*.
2. Copie `GST-Deck-plugin.zip` para o Deck e use *Install Plugin from ZIP*.
3. Na primeira vez o plugin extrai o Python portátil (~1 min) e baixa os modelos.

## Estrutura

| Arquivo | Função |
|---|---|
| `plugin.json` | manifesto do Decky (roda como root: `flags: ["root"]`) |
| `main.py` | backend do Decky: inicia o `worker.py` como usuário `deck`, com o ambiente da sessão gamescope, e repassa as chamadas da interface |
| `worker.py` | processo de trabalho (Python 3.11 portátil): comandos JSON por stdin/stdout |
| `src/index.tsx` | interface (React, `@decky/ui`); compilada para `dist/index.js` |
| `gst/` | núcleo: áudio, Whisper, tradução, OCR, overlay |
| `gst/ocr/gamescope_grab.py` | captura da tela com `gamescopectl screenshot` (NV12 cru, ~20 ms; funciona em tela cheia Vulkan/DX) |
| `gst/ocr/x11_grab.py` | captura alternativa pela janela X11 do jogo |
| `gst/audio_capture/voice_detector.py` | detector de voz (Silero VAD) do modo "OCR só quando houver voz": o áudio só dispara o OCR, sem Whisper |
| `gst/overlay/deck_overlay.py` | legenda: janela X11 ARGB com `GAMESCOPE_EXTERNAL_OVERLAY` |
| `python3.11-portable.tar.gz` | Python 3.11 com todas as dependências (não está no zip do código-fonte por ter ~600 MB; está dentro do zip do plugin) |

## Compilar

```bash
npm install          # ou pnpm install
npm run build        # gera dist/index.js
cd .. && python empacotar_decky.py   # gera decky-gst-release.zip
```

O `empacotar_decky.py` precisa do `python3.11-portable.tar.gz` dentro de `decky-gst/`.
Para obtê-lo, extraia do `GST-Deck-plugin.zip` (pasta `gst/`).

## No aparelho

- Plugin: `~/homebrew/plugins/gst` (dono root)
- Configuração: `~/homebrew/settings/gst/config.json`
- Logs: `~/homebrew/logs/gst/` (`worker.log` = saída de erro do worker)
- Modelo de tradução otimizado: `~/.cache/gst/` (convertido na primeira execução)

## Limitações conhecidas

- GPU do Deck (AMD) não acelera Whisper/NLLB/OCR (só CUDA); tudo roda na CPU,
  limitado a 3 núcleos e prioridade baixa para não travar o jogo.
- Não use o nó PipeWire `gamescope` para capturar a tela: no gamescope 3.16 ele
  derruba o modo jogo (assert em `pipewire.cpp destroy_buffer`) quando o leitor
  se desconecta. Por isso a captura é feita com `gamescopectl screenshot`.
- Latência típica: OCR ~3 s por diálogo; áudio ~1-2 s após cada trecho de fala.

## Apoie o projeto (doação voluntária)

O GST é e continuará gratuito. Se ele te ajudou e você quiser apoiar o
desenvolvimento, qualquer valor é bem-vindo — mas não é obrigatório.

- **Pix:** `vmsmelo100@gmail.com` (ou o QR code em `pix-qrcode.png`; também aparece no plugin, em Ajuda → "Apoiar o GST")
- **PayPal:** `melovnicius31@gmail.com`
