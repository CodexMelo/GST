import {
  ButtonItem,
  DialogButton,
  DropdownItem,
  Focusable,
  Navigation,
  PanelSection,
  PanelSectionRow,
  SliderField,
  Spinner,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import {
  addEventListener,
  callable,
  definePlugin,
  removeEventListener,
  routerHook,
  toaster,
} from "@decky/api";
import { useEffect, useRef, useState } from "react";
import { FaClosedCaptioning } from "react-icons/fa";

// ---------------- Backend ----------------
type Region = { name: string; x: number; y: number; w: number; h: number; enabled?: boolean };
type State = {
  running: boolean;
  ocr_running: boolean;
  status: string;
  last_subtitle: string;
  last_lang: string;
  device_name: string | null;
  whisper_model: string;
  target_language: string;
  regions: Region[];
  toast_subtitles: boolean;
  subtitle_mode: Mode;
  overlay_font_size: number;
  overlay_position: string;
  overlay_opacity: number;
  ocr_source_language: string;
  ocr_trigger?: string;
};
type Mode = "overlay" | "toast" | "panel";
type Result = { ok: boolean; message?: string };

const getState = callable<[], State>("get_state");
const listDevices = callable<[], { name: string }[]>("list_audio_devices");
const startCapture = callable<[device_name: string | null], Result>("start_capture");
const stopCapture = callable<[], Result>("stop_capture");
const setTargetLang = callable<[lang: string], Result>("set_target_language");
const setSourceLang = callable<[lang: string], Result>("set_source_language");
const setModel = callable<[model: string], Result>("set_whisper_model");
const setOption = callable<[section: string, key: string, value: any], Result>("set_option");
const ocrStart = callable<[], Result>("ocr_start");
const ocrStop = callable<[], Result>("ocr_stop");
const ocrAddRegion = callable<[name: string, x: number, y: number, w: number, h: number], Result>("ocr_add_region");
const ocrRemoveRegion = callable<[idx: number], Result>("ocr_remove_region");
const ocrListRegions = callable<[], Region[]>("ocr_list_regions");
const snapshot = callable<[], { ok: boolean; message?: string; image?: string }>("snapshot");
const overlayPreview = callable<[], Result>("overlay_preview");
const diagnose = callable<[], { ok: boolean; lines: string[] }>("diagnose");

// Tela do Steam Deck (modo jogo)
const SCREEN_W = 1280;
const SCREEN_H = 800;

const LANGS: [string, string][] = [
  ["pt", "Português (BR)"], ["en", "Inglês"], ["es", "Espanhol"], ["fr", "Francês"],
  ["de", "Alemão"], ["it", "Italiano"], ["ja", "Japonês"], ["ko", "Coreano"],
  ["zh", "Chinês (Simplificado)"], ["ru", "Russo"], ["ar", "Árabe"], ["hi", "Hindi"],
  ["tr", "Turco"], ["pl", "Polonês"], ["nl", "Holandês"], ["sv", "Sueco"],
  ["uk", "Ucraniano"], ["cs", "Tcheco"], ["el", "Grego"], ["he", "Hebraico"],
  ["th", "Tailandês"], ["vi", "Vietnamita"], ["id", "Indonésio"], ["ro", "Romeno"],
  ["hu", "Húngaro"], ["fi", "Finlandês"], ["da", "Dinamarquês"], ["no", "Norueguês"],
];
const MODELS = ["tiny", "base", "small"];
const GAME_LANGS: [string, string][] = [
  ["auto", "Automático"], ["en", "Inglês"], ["ja", "Japonês"], ["es", "Espanhol"], ["fr", "Francês"],
  ["de", "Alemão"], ["it", "Italiano"], ["ru", "Russo"], ["ko", "Coreano"], ["zh", "Chinês"], ["pt", "Português"],
];

// ---------------- Estado global ----------------
// O painel do Decky é desmontado sempre que o menu fecha; os eventos ficam
// registrados aqui (no nível do plugin) para não perder legenda/status.
const live = {
  status: "",
  subtitle: "",
  lang: "",
  running: false,
  ocrRunning: false,
  mode: "overlay" as Mode,
  listeners: new Set<() => void>(),
};
const notify = () => live.listeners.forEach((f) => f());

function useLive() {
  const [, force] = useState(0);
  useEffect(() => {
    const f = () => force((n) => n + 1);
    live.listeners.add(f);
    return () => {
      live.listeners.delete(f);
    };
  }, []);
  return live;
}

const toastErr = (e: any) =>
  toaster.toast({ title: "GST erro", body: String(e?.message ?? e).slice(0, 200) });

// ---------------- Interface ----------------
function Content() {
  const s = useLive();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [devices, setDevices] = useState<{ name: string }[]>([]);
  const [device, setDevice] = useState<string | null>(null);
  const [model, setModelState] = useState("base");
  const [targetLang, setTargetLangState] = useState("pt");
  const [regions, setRegions] = useState<Region[]>([]);
  const [rx, setRx] = useState(140);
  const [ry, setRy] = useState(600);
  const [rw, setRw] = useState(1000);
  const [rh, setRh] = useState(160);
  const [diag, setDiag] = useState<string[] | null>(null);
  const [editRegion, setEditRegion] = useState(false);
  const [fontSize, setFontSize] = useState(26);
  const [position, setPosition] = useState("bottom");
  const [opacity, setOpacity] = useState(55);
  const [gameLang, setGameLang] = useState("auto");
  const [voiceOnly, setVoiceOnly] = useState(false);
  const [showDonate, setShowDonate] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const [st, devs] = await Promise.all([getState(), listDevices()]);
        live.running = st.running;
        live.ocrRunning = st.ocr_running;
        live.mode = st.subtitle_mode || "overlay";
        setFontSize(st.overlay_font_size || 26);
        setPosition(st.overlay_position || "bottom");
        setOpacity(Math.round((st.overlay_opacity ?? 0.55) * 100));
        setGameLang(st.ocr_source_language || "auto");
        setVoiceOnly(st.ocr_trigger === "voice");
        if (st.status) live.status = st.status;
        if (st.last_subtitle) live.subtitle = st.last_subtitle;
        if (st.last_lang) live.lang = st.last_lang;
        notify();
        setModelState(st.whisper_model || "base");
        setTargetLangState(st.target_language || "pt");
        setRegions(st.regions || []);
        setDevices(devs || []);
        const names = (devs || []).map((d) => d.name);
        setDevice(st.device_name && names.includes(st.device_name) ? st.device_name : names[0] ?? null);
      } catch (e) {
        toastErr(e);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const run = async (fn: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      toastErr(e);
    } finally {
      setBusy(false);
    }
  };

  const onToggleCapture = () =>
    run(async () => {
      if (s.running) {
        await stopCapture();
        live.running = false;
        live.status = "Parado";
      } else {
        live.status = "Carregando modelos...";
        notify();
        const r = await startCapture(device);
        if (!r?.ok) {
          live.status = r?.message ?? "Erro ao iniciar";
          toaster.toast({ title: "GST", body: live.status });
        } else live.running = true;
      }
      notify();
    });

  const onToggleOcr = () =>
    run(async () => {
      if (s.ocrRunning) {
        await ocrStop();
        live.ocrRunning = false;
      } else {
        live.status = "Carregando OCR e tradutor...";
        notify();
        const r = await ocrStart();
        if (r?.ok) live.ocrRunning = true;
        else toaster.toast({ title: "OCR", body: r?.message ?? "erro" });
      }
      notify();
    });

  const refreshRegions = async () => setRegions((await ocrListRegions()) || []);

  if (loading) {
    return (
      <PanelSection>
        <PanelSectionRow>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <Spinner style={{ width: 20, height: 20 }} /> Iniciando GST...
          </div>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const deviceOptions = devices.map((d) => ({ label: d.name, data: d.name }));

  return (
    <>
      <PanelSection title="Legenda">
        <PanelSectionRow>
          <div style={{ fontSize: 12, opacity: 0.8 }}>
            {s.status || (s.running ? "Capturando" : "Parado")}
            {s.lang ? ` · idioma: ${s.lang}` : ""}
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div
            style={{
              fontSize: 14,
              minHeight: 40,
              padding: 8,
              background: "rgba(0,0,0,0.4)",
              borderRadius: 6,
              wordBreak: "break-word",
            }}
          >
            {s.subtitle || (s.running || s.ocrRunning ? "Aguardando fala..." : "—")}
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label="Mostrar legenda"
            selectedOption={s.mode}
            rgOptions={[
              { label: "Na tela, por cima do jogo", data: "overlay" },
              { label: "Como notificação", data: "toast" },
              { label: "Só neste painel", data: "panel" },
            ]}
            onChange={(o) => {
              live.mode = o.data;
              notify();
              setOption("decky", "subtitle_mode", o.data).catch(toastErr);
            }}
          />
        </PanelSectionRow>
        {s.mode === "overlay" && (
          <>
            <PanelSectionRow>
              <SliderField label="Tamanho da letra" value={fontSize} min={16} max={40} step={1} showValue
                onChange={(v) => { setFontSize(v); setOption("decky", "overlay_font_size", v).catch(toastErr); }} />
            </PanelSectionRow>
            <PanelSectionRow>
              <SliderField label="Fundo (opacidade %)" value={opacity} min={0} max={100} step={5} showValue
                onChange={(v) => { setOpacity(v); setOption("decky", "overlay_opacity", v / 100).catch(toastErr); }} />
            </PanelSectionRow>
            <PanelSectionRow>
              <DropdownItem
                label="Posição"
                selectedOption={position}
                rgOptions={[{ label: "Embaixo", data: "bottom" }, { label: "Em cima", data: "top" }]}
                onChange={(o) => { setPosition(o.data); setOption("decky", "overlay_position", o.data).catch(toastErr); }}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => overlayPreview().catch(toastErr)}>
                Ver exemplo na tela
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}
      </PanelSection>

      <PanelSection title="Idiomas (áudio e OCR)">
        <PanelSectionRow>
          <DropdownItem
            label="Idioma original do jogo"
            description="Automático: o áudio detecta sozinho; no OCR, texto em alfabeto latino é tratado como inglês"
            selectedOption={gameLang}
            rgOptions={GAME_LANGS.map(([data, label]) => ({ label, data }))}
            onChange={(o) => { setGameLang(o.data); setSourceLang(o.data).catch(toastErr); }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label="Traduzir para (saída)"
            selectedOption={targetLang}
            rgOptions={LANGS.map(([data, label]) => ({ label, data }))}
            onChange={(o) => {
              setTargetLangState(o.data);
              setTargetLang(o.data).catch(toastErr);
            }}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Áudio">
        <PanelSectionRow>
          {deviceOptions.length > 0 ? (
            <DropdownItem
              label="Dispositivo"
              selectedOption={device}
              rgOptions={deviceOptions}
              onChange={(o) => setDevice(o.data)}
            />
          ) : (
            <div style={{ fontSize: 12, color: "#f88" }}>
              Nenhum dispositivo de áudio encontrado. Rode o Diagnóstico.
            </div>
          )}
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label="Modelo Whisper"
            selectedOption={model}
            rgOptions={MODELS.map((m) => ({ label: m, data: m }))}
            onChange={(o) => {
              setModelState(o.data);
              setModel(o.data).catch(toastErr);
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => {
            if (!s.running && !device) {
              toaster.toast({ title: "GST", body: "Nenhum dispositivo de áudio. Rode o Diagnóstico." });
              return;
            }
            onToggleCapture();
          }}>
            {busy ? "Aguarde..." : s.running ? "Parar captura de áudio" : "Iniciar captura de áudio"}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="OCR de tela">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => {
            if (!s.ocrRunning && regions.length === 0) {
              toaster.toast({ title: "OCR", body: "Selecione uma área primeiro" });
              return;
            }
            onToggleOcr();
          }}>
            {s.ocrRunning ? "Parar OCR" : "Iniciar OCR"}
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Ler só quando houver voz"
            description="O áudio detecta a fala e o OCR traduz a legenda do jogo. Gasta bem menos CPU; não lê textos sem voz (menus)."
            checked={voiceOnly}
            onChange={(v) => { setVoiceOnly(v); setOption("ocr", "trigger", v ? "voice" : "always").catch(toastErr); }} />
        </PanelSectionRow>
        {regions.map((r, i) => (
          <PanelSectionRow key={i}>
            <ButtonItem
              label={`${r.name}: ${r.x},${r.y} · ${r.w}×${r.h}`}
              onClick={() =>
                run(async () => {
                  await ocrRemoveRegion(i);
                  await refreshRegions();
                })
              }
            >
              Remover
            </ButtonItem>
          </PanelSectionRow>
        ))}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => openRegionPicker()}>
            Selecionar área na tela (toque)
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Ajuste manual" description="Definir a área com controles deslizantes"
            checked={editRegion} onChange={setEditRegion} />
        </PanelSectionRow>
        {editRegion && (
          <>
          <PanelSectionRow>
            <SliderField label="X" value={rx} min={0} max={SCREEN_W - 20} step={10} showValue
              onChange={(v) => { setRx(v); if (rw > SCREEN_W - v) setRw(SCREEN_W - v); }} />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField label="Y" value={ry} min={0} max={SCREEN_H - 20} step={10} showValue
              onChange={(v) => { setRy(v); if (rh > SCREEN_H - v) setRh(SCREEN_H - v); }} />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField label="Largura" value={rw} min={20} max={SCREEN_W - rx} step={10} showValue onChange={setRw} />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField label="Altura" value={rh} min={20} max={SCREEN_H - ry} step={10} showValue onChange={setRh} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() =>
                run(async () => {
                  setEditRegion(false);
                  const r = await ocrAddRegion(`Região ${regions.length + 1}`, rx, ry, rw, rh);
                  if (!r?.ok) toaster.toast({ title: "OCR", body: r?.message ?? "erro" });
                  await refreshRegions();
                })
              }
            >
              Adicionar região
            </ButtonItem>
          </PanelSectionRow>
          </>
        )}
      </PanelSection>

      <PanelSection title="Ajuda">
        <PanelSectionRow>
          <div style={{ fontSize: 12, opacity: 0.7, textAlign: "center", width: "100%" }}>
            GST – Game Subtitle Translator · Criado por Yggdrasi_Melo
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setShowDonate(!showDonate)}>
            {showDonate ? "Fechar" : "Apoiar o GST (doação voluntária)"}
          </ButtonItem>
        </PanelSectionRow>
        {showDonate && (
          <PanelSectionRow>
            <Focusable style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6, width: "100%", fontSize: 12 }}>
              <div style={{ textAlign: "center", opacity: 0.85 }}>
                O GST é gratuito. Se ele te ajudou, qualquer valor é bem-vindo, mas não é obrigatório.
              </div>
              <div style={{ fontWeight: "bold" }}>Pix (aponte a câmera do banco)</div>
              <img src={PIX_QR} style={{ width: 170, height: 170, imageRendering: "pixelated", borderRadius: 6 }} />
              <div>Chave Pix: {PIX_KEY}</div>
              <div style={{ fontWeight: "bold", marginTop: 6 }}>PayPal</div>
              <div>{PAYPAL_EMAIL}</div>
            </Focusable>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() =>
              run(async () => {
                setDiag(["Testando..."]);
                const d = await diagnose();
                setDiag(d?.lines ?? ["Sem resposta"]);
              })
            }
          >
            Diagnóstico
          </ButtonItem>
        </PanelSectionRow>
        {diag && (
          <PanelSectionRow>
            <Focusable onActivate={() => {}} style={{ fontSize: 10, fontFamily: "monospace", whiteSpace: "pre-wrap", wordBreak: "break-all" }}>
              {diag.map((l, i) => (
                <div key={i} style={{ color: l.startsWith("ERRO") ? "#f88" : undefined }}>{l}</div>
              ))}
            </Focusable>
          </PanelSectionRow>
        )}
      </PanelSection>
    </>
  );
}

// ---------------- Seleção de área por toque ----------------
const REGION_ROUTE = "/gst-region";

// Doação voluntária (o GST é e continua gratuito)
const PIX_KEY = "vmsmelo100@gmail.com";
const PAYPAL_EMAIL = "melovnicius31@gmail.com";
// QR do Pix "copia e cola" (BR Code estático, sem valor fixo)
const PIX_QR = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAPUAAAD1AQAAAACgyo7IAAACu0lEQVR42u2ZMa6cQBBEe01AyBHmJnAxpEXiYnCTOcKGE6xoV9WwluXgW7JkqYJPwOcvSaumu/p1E/nl1eL7/V/eHxExXjHUmKeseU17HTPfBT9HaT/i6+t/v488EabiGy/Gd8Qz2zztqSAd4ntFGY9p4036bdGC8R2x2sR3vqDa436ikgzXKb7ckYvTO+KRuC3S1CQ+5t+h5+ldkH9DtoW/meSf6vd8reWPm0v96jpYFUtSP4iIQ95K9x+L/AucpeqX+dfrY0+8e6bF+a7RHrnXzNfKdIR+M0RsLBKP+AoKdkhZC0yGQeKG3yz0O3NTEVcFlBfC1Umjp3icLxsuBRuT+gX8JRYeN9qdQ3wXtEL+bfHhg63QCVHYHvl3IvXUNVAQa1E5N6ajUf71qFgklUpSP5zv6REfjxGpx66GgJiELBLoN5vkHzHgQZMmZNH6oCRb72zCpx+vQ6TqxE+VbkVOpoe/qNOyf/RL+beVZsMHbz0wCVc+sP/y78OnPlJ8f5H/2E7EzwJXD3/urEw++P3JxV869e0VBbuSn6N0kiakutQvum6VyYj/6DnE/fTQD7U6dyCNG1LZiVkkJnxf5cqd7wkx6nQanEzmN4yWEIwQ2G4RN5/+If9DfMg/JOGsSulOs3v430qtyPeceokzo5hwseE/Laz6pBk81Y6m4cMvMkFN5cJB8Z8LnwINcqQ/d1LQjf7XTPhPCz9S8yiIZusY6Tku84eOVk1YfMCpUrjVTPiPbUImM3J1ICVbiKS5yfKYj7Ta7fzHTYf8hT05ffZXHMi7kijdm1/CZv8nql/ys9Vdfu18bfanQ80PPzP/pN+QRvvxm/ru/d/bhv/694X+jz59bCEI1EziE1/fildRPa05mo2/8PsRVNPWivoVLbHSZf/H+tXUdvUmvPOQkyaz2/jf9/fTf3z/E5wgWvsYEsWdAAAAAElFTkSuQmCC";

// A foto do jogo precisa ser tirada ANTES de abrir a tela de seleção: com ela
// aberta, o jogo sai de foco e a captura vem preta (ou branca).
let pendingShot: { ok: boolean; message?: string; image?: string } | null = null;

async function openRegionPicker(wait = 0) {
  if (wait) await new Promise((r) => setTimeout(r, wait));
  try {
    pendingShot = await snapshot();
  } catch (e: any) {
    pendingShot = { ok: false, message: String(e?.message ?? e) };
  }
  Navigation.CloseSideMenus();
  Navigation.Navigate(REGION_ROUTE);
}

function RegionPicker() {
  const [img, setImg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rect, setRect] = useState<{ x: number; y: number; w: number; h: number } | null>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    const r = pendingShot;
    pendingShot = null;
    if (r?.ok && r.image) setImg(r.image);
    else setErr(r?.message ?? "Falha ao capturar a tela");
  }, []);
  // nova foto: volta ao jogo, espera ele aparecer, fotografa e reabre
  const load = () => {
    Navigation.NavigateBack();
    openRegionPicker(900);
  };

  // posição do dedo/mouse em coordenadas da tela do Deck (1280x800)
  const toScreen = (e: React.PointerEvent) => {
    const b = box.current!.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(SCREEN_W, ((e.clientX - b.left) / b.width) * SCREEN_W)),
      y: Math.max(0, Math.min(SCREEN_H, ((e.clientY - b.top) / b.height) * SCREEN_H)),
    };
  };
  const onDown = (e: React.PointerEvent) => {
    (e.target as Element).setPointerCapture?.(e.pointerId);
    start.current = toScreen(e);
    setDragging(true);
    setRect({ ...start.current, w: 0, h: 0 });
  };
  const onMove = (e: React.PointerEvent) => {
    if (!start.current) return;
    const p = toScreen(e), s0 = start.current;
    setRect({ x: Math.min(s0.x, p.x), y: Math.min(s0.y, p.y), w: Math.abs(p.x - s0.x), h: Math.abs(p.y - s0.y) });
  };
  const onUp = () => {
    start.current = null;
    setDragging(false);
  };

  const save = async () => {
    if (!rect || rect.w < 20 || rect.h < 10) {
      toaster.toast({ title: "OCR", body: "Arraste o dedo para marcar uma área maior" });
      return;
    }
    try {
      const regions = (await ocrListRegions()) || [];
      const r = await ocrAddRegion(`Região ${regions.length + 1}`,
        Math.round(rect.x), Math.round(rect.y), Math.round(rect.w), Math.round(rect.h));
      toaster.toast({ title: "OCR", body: r?.ok ? "Área salva. Inicie o OCR no menu." : r?.message ?? "erro" });
      if (r?.ok) Navigation.NavigateBack();
    } catch (e) {
      toastErr(e);
    }
  };

  const pct = (v: number, t: number) => `${(v / t) * 100}%`;
  // diálogos costumam ficar embaixo: barra em cima, a não ser que a área marcada esteja lá
  const barOnTop = !rect || rect.y + rect.h / 2 > SCREEN_H * 0.45;
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 9999, background: "#000", color: "#fff" }}>
      <div
        ref={box}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        style={{ position: "absolute", inset: 0, touchAction: "none", userSelect: "none" }}
      >
        {img && <img src={img} draggable={false} style={{ width: "100%", height: "100%", display: "block", pointerEvents: "none" }} />}
        {img && !rect && (
          <div style={{ position: "absolute", top: "42%", left: 0, right: 0, textAlign: "center", fontSize: 20,
            textShadow: "0 0 6px #000, 0 0 3px #000", pointerEvents: "none" }}>
            Arraste o dedo (ou o trackpad) sobre a área onde aparece o texto do jogo
          </div>
        )}
        {rect && (
          <div style={{ position: "absolute", left: pct(rect.x, SCREEN_W), top: pct(rect.y, SCREEN_H),
            width: pct(rect.w, SCREEN_W), height: pct(rect.h, SCREEN_H), border: "3px solid #1a9fff",
            background: "rgba(26,159,255,0.15)", boxShadow: "0 0 0 9999px rgba(0,0,0,0.45)", pointerEvents: "none" }}>
            <div style={{ position: "absolute", top: -26, left: 0, fontSize: 14, background: "#1a9fff", padding: "2px 6px", borderRadius: 4 }}>
              {Math.round(rect.w)} × {Math.round(rect.h)}
            </div>
          </div>
        )}
        {!img && !err && (
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 10 }}>
            <Spinner style={{ width: 28, height: 28 }} /> Capturando a tela do jogo...
          </div>
        )}
        {err && (
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18, padding: 40, textAlign: "center" }}>
            {err}
          </div>
        )}
      </div>
      <Focusable
        flow-children="horizontal"
        onCancelButton={() => Navigation.NavigateBack()}
        style={{
          position: "absolute", left: "50%", transform: "translateX(-50%)",
          ...(barOnTop ? { top: 12 } : { bottom: 12 }),
          display: dragging ? "none" : "flex", gap: 12, padding: 8, borderRadius: 10,
          background: "rgba(0,0,0,0.6)",
        }}
      >
        <DialogButton style={{ width: 170, minWidth: 0 }} onClick={save}>Salvar área</DialogButton>
        <DialogButton style={{ width: 170, minWidth: 0 }} onClick={load}>Nova foto</DialogButton>
        <DialogButton style={{ width: 170, minWidth: 0 }} onClick={() => Navigation.NavigateBack()}>Cancelar</DialogButton>
      </Focusable>
    </div>
  );
}

export default definePlugin(() => {
  routerHook.addRoute(REGION_ROUTE, RegionPicker, { exact: true });
  const onStatus = addEventListener("gst_status", (d: any) => {
    live.status = d?.message ?? "";
    live.running = d?.status === "running";
    if (typeof d?.ocr_running === "boolean") live.ocrRunning = d.ocr_running;
    notify();
  });
  const onSub = addEventListener("gst_subtitle", (d: any) => {
    live.subtitle = d?.text ?? "";
    notify();
    if (live.mode === "toast" && live.subtitle) {
      toaster.toast({ title: "GST", body: live.subtitle, duration: 4000, playSound: false, showToast: true });
    }
  });
  const onLang = addEventListener("gst_language", (d: any) => {
    live.lang = d?.lang ?? "";
    notify();
  });
  const onErr = addEventListener("gst_error", (d: any) => {
    toaster.toast({ title: "GST erro", body: String(d?.message ?? "").slice(0, 200) });
  });

  return {
    name: "GST",
    titleView: <div className={staticClasses.Title}>Game Subtitle Translator</div>,
    content: <Content />,
    icon: <FaClosedCaptioning />,
    onDismount() {
      routerHook.removeRoute(REGION_ROUTE);
      removeEventListener("gst_status", onStatus);
      removeEventListener("gst_subtitle", onSub);
      removeEventListener("gst_language", onLang);
      removeEventListener("gst_error", onErr);
    },
  };
});
