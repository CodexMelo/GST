const manifest = {"name":"gst"};
const API_VERSION = 3;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const addEventListener = api.addEventListener;
const removeEventListener = api.removeEventListener;
const routerHook = api.routerHook;
const toaster = api.toaster;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

var DefaultContext = {
  color: undefined,
  size: undefined,
  className: undefined,
  style: undefined,
  attr: undefined
};
var IconContext = SP_REACT.createContext && /*#__PURE__*/SP_REACT.createContext(DefaultContext);

var _excluded = ["attr", "size", "title"];
function _objectWithoutProperties(e, t) { if (null == e) return {}; var o, r, i = _objectWithoutPropertiesLoose(e, t); if (Object.getOwnPropertySymbols) { var n = Object.getOwnPropertySymbols(e); for (r = 0; r < n.length; r++) o = n[r], -1 === t.indexOf(o) && {}.propertyIsEnumerable.call(e, o) && (i[o] = e[o]); } return i; }
function _objectWithoutPropertiesLoose(r, e) { if (null == r) return {}; var t = {}; for (var n in r) if ({}.hasOwnProperty.call(r, n)) { if (-1 !== e.indexOf(n)) continue; t[n] = r[n]; } return t; }
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), true).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: true, configurable: true, writable: true }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == typeof i ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != typeof t || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r); if ("object" != typeof i) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function Tree2Element(tree) {
  return tree && tree.map((node, i) => /*#__PURE__*/SP_REACT.createElement(node.tag, _objectSpread({
    key: i
  }, node.attr), Tree2Element(node.child)));
}
function GenIcon(data) {
  return props => /*#__PURE__*/SP_REACT.createElement(IconBase, _extends({
    attr: _objectSpread({}, data.attr)
  }, props), Tree2Element(data.child));
}
function IconBase(props) {
  var elem = conf => {
    var attr = props.attr,
      size = props.size,
      title = props.title,
      svgProps = _objectWithoutProperties(props, _excluded);
    var computedSize = size || conf.size || "1em";
    var className;
    if (conf.className) className = conf.className;
    if (props.className) className = (className ? className + " " : "") + props.className;
    return /*#__PURE__*/SP_REACT.createElement("svg", _extends({
      stroke: "currentColor",
      fill: "currentColor",
      strokeWidth: "0"
    }, conf.attr, attr, svgProps, {
      className: className,
      style: _objectSpread(_objectSpread({
        color: props.color || conf.color
      }, conf.style), props.style),
      height: computedSize,
      width: computedSize,
      xmlns: "http://www.w3.org/2000/svg"
    }), title && /*#__PURE__*/SP_REACT.createElement("title", null, title), props.children);
  };
  return IconContext !== undefined ? /*#__PURE__*/SP_REACT.createElement(IconContext.Consumer, null, conf => elem(conf)) : elem(DefaultContext);
}

// THIS FILE IS AUTO GENERATED
function FaClosedCaptioning (props) {
  return GenIcon({"attr":{"viewBox":"0 0 512 512"},"child":[{"tag":"path","attr":{"d":"M464 64H48C21.5 64 0 85.5 0 112v288c0 26.5 21.5 48 48 48h416c26.5 0 48-21.5 48-48V112c0-26.5-21.5-48-48-48zM218.1 287.7c2.8-2.5 7.1-2.1 9.2.9l19.5 27.7c1.7 2.4 1.5 5.6-.5 7.7-53.6 56.8-172.8 32.1-172.8-67.9 0-97.3 121.7-119.5 172.5-70.1 2.1 2 2.5 3.2 1 5.7l-17.5 30.5c-1.9 3.1-6.2 4-9.1 1.7-40.8-32-94.6-14.9-94.6 31.2.1 48 51.1 70.5 92.3 32.6zm190.4 0c2.8-2.5 7.1-2.1 9.2.9l19.5 27.7c1.7 2.4 1.5 5.6-.5 7.7-53.5 56.9-172.7 32.1-172.7-67.9 0-97.3 121.7-119.5 172.5-70.1 2.1 2 2.5 3.2 1 5.7L420 222.2c-1.9 3.1-6.2 4-9.1 1.7-40.8-32-94.6-14.9-94.6 31.2 0 48 51 70.5 92.2 32.6z"},"child":[]}]})(props);
}

const getState = callable("get_state");
const listDevices = callable("list_audio_devices");
const startCapture = callable("start_capture");
const stopCapture = callable("stop_capture");
const setTargetLang = callable("set_target_language");
const setSourceLang = callable("set_source_language");
const setModel = callable("set_whisper_model");
const setOption = callable("set_option");
const ocrStart = callable("ocr_start");
const ocrStop = callable("ocr_stop");
const ocrAddRegion = callable("ocr_add_region");
const ocrRemoveRegion = callable("ocr_remove_region");
const ocrListRegions = callable("ocr_list_regions");
const snapshot = callable("snapshot");
const overlayPreview = callable("overlay_preview");
const diagnose = callable("diagnose");
// Tela do Steam Deck (modo jogo)
const SCREEN_W = 1280;
const SCREEN_H = 800;
const LANGS = [
    ["pt", "Português (BR)"], ["en", "Inglês"], ["es", "Espanhol"], ["fr", "Francês"],
    ["de", "Alemão"], ["it", "Italiano"], ["ja", "Japonês"], ["ko", "Coreano"],
    ["zh", "Chinês (Simplificado)"], ["ru", "Russo"], ["ar", "Árabe"], ["hi", "Hindi"],
    ["tr", "Turco"], ["pl", "Polonês"], ["nl", "Holandês"], ["sv", "Sueco"],
    ["uk", "Ucraniano"], ["cs", "Tcheco"], ["el", "Grego"], ["he", "Hebraico"],
    ["th", "Tailandês"], ["vi", "Vietnamita"], ["id", "Indonésio"], ["ro", "Romeno"],
    ["hu", "Húngaro"], ["fi", "Finlandês"], ["da", "Dinamarquês"], ["no", "Norueguês"],
];
const MODELS = ["tiny", "base", "small"];
const GAME_LANGS = [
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
    mode: "overlay",
    listeners: new Set(),
};
const notify = () => live.listeners.forEach((f) => f());
function useLive() {
    const [, force] = SP_REACT.useState(0);
    SP_REACT.useEffect(() => {
        const f = () => force((n) => n + 1);
        live.listeners.add(f);
        return () => {
            live.listeners.delete(f);
        };
    }, []);
    return live;
}
const toastErr = (e) => toaster.toast({ title: "GST erro", body: String(e?.message ?? e).slice(0, 200) });
// ---------------- Interface ----------------
function Content() {
    const s = useLive();
    const [loading, setLoading] = SP_REACT.useState(true);
    const [busy, setBusy] = SP_REACT.useState(false);
    const [devices, setDevices] = SP_REACT.useState([]);
    const [device, setDevice] = SP_REACT.useState(null);
    const [model, setModelState] = SP_REACT.useState("base");
    const [targetLang, setTargetLangState] = SP_REACT.useState("pt");
    const [regions, setRegions] = SP_REACT.useState([]);
    const [rx, setRx] = SP_REACT.useState(140);
    const [ry, setRy] = SP_REACT.useState(600);
    const [rw, setRw] = SP_REACT.useState(1000);
    const [rh, setRh] = SP_REACT.useState(160);
    const [diag, setDiag] = SP_REACT.useState(null);
    const [editRegion, setEditRegion] = SP_REACT.useState(false);
    const [fontSize, setFontSize] = SP_REACT.useState(26);
    const [position, setPosition] = SP_REACT.useState("bottom");
    const [opacity, setOpacity] = SP_REACT.useState(55);
    const [gameLang, setGameLang] = SP_REACT.useState("auto");
    const [voiceOnly, setVoiceOnly] = SP_REACT.useState(false);
    const [showDonate, setShowDonate] = SP_REACT.useState(false);
    SP_REACT.useEffect(() => {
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
                if (st.status)
                    live.status = st.status;
                if (st.last_subtitle)
                    live.subtitle = st.last_subtitle;
                if (st.last_lang)
                    live.lang = st.last_lang;
                notify();
                setModelState(st.whisper_model || "base");
                setTargetLangState(st.target_language || "pt");
                setRegions(st.regions || []);
                setDevices(devs || []);
                const names = (devs || []).map((d) => d.name);
                setDevice(st.device_name && names.includes(st.device_name) ? st.device_name : names[0] ?? null);
            }
            catch (e) {
                toastErr(e);
            }
            finally {
                setLoading(false);
            }
        })();
    }, []);
    const run = async (fn) => {
        if (busy)
            return;
        setBusy(true);
        try {
            await fn();
        }
        catch (e) {
            toastErr(e);
        }
        finally {
            setBusy(false);
        }
    };
    const onToggleCapture = () => run(async () => {
        if (s.running) {
            await stopCapture();
            live.running = false;
            live.status = "Parado";
        }
        else {
            live.status = "Carregando modelos...";
            notify();
            const r = await startCapture(device);
            if (!r?.ok) {
                live.status = r?.message ?? "Erro ao iniciar";
                toaster.toast({ title: "GST", body: live.status });
            }
            else
                live.running = true;
        }
        notify();
    });
    const onToggleOcr = () => run(async () => {
        if (s.ocrRunning) {
            await ocrStop();
            live.ocrRunning = false;
        }
        else {
            live.status = "Carregando OCR e tradutor...";
            notify();
            const r = await ocrStart();
            if (r?.ok)
                live.ocrRunning = true;
            else
                toaster.toast({ title: "OCR", body: r?.message ?? "erro" });
        }
        notify();
    });
    const refreshRegions = async () => setRegions((await ocrListRegions()) || []);
    if (loading) {
        return (SP_JSX.jsx(DFL.PanelSection, { children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { display: "flex", gap: 8, alignItems: "center" }, children: [SP_JSX.jsx(DFL.Spinner, { style: { width: 20, height: 20 } }), " Iniciando GST..."] }) }) }));
    }
    const deviceOptions = devices.map((d) => ({ label: d.name, data: d.name }));
    return (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsxs(DFL.PanelSection, { title: "Legenda", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { fontSize: 12, opacity: 0.8 }, children: [s.status || (s.running ? "Capturando" : "Parado"), s.lang ? ` · idioma: ${s.lang}` : ""] }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: {
                                fontSize: 14,
                                minHeight: 40,
                                padding: 8,
                                background: "rgba(0,0,0,0.4)",
                                borderRadius: 6,
                                wordBreak: "break-word",
                            }, children: s.subtitle || (s.running || s.ocrRunning ? "Aguardando fala..." : "—") }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Mostrar legenda", selectedOption: s.mode, rgOptions: [
                                { label: "Na tela, por cima do jogo", data: "overlay" },
                                { label: "Como notificação", data: "toast" },
                                { label: "Só neste painel", data: "panel" },
                            ], onChange: (o) => {
                                live.mode = o.data;
                                notify();
                                setOption("decky", "subtitle_mode", o.data).catch(toastErr);
                            } }) }), s.mode === "overlay" && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "Tamanho da letra", value: fontSize, min: 16, max: 40, step: 1, showValue: true, onChange: (v) => { setFontSize(v); setOption("decky", "overlay_font_size", v).catch(toastErr); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "Fundo (opacidade %)", value: opacity, min: 0, max: 100, step: 5, showValue: true, onChange: (v) => { setOpacity(v); setOption("decky", "overlay_opacity", v / 100).catch(toastErr); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Posi\u00E7\u00E3o", selectedOption: position, rgOptions: [{ label: "Embaixo", data: "bottom" }, { label: "Em cima", data: "top" }], onChange: (o) => { setPosition(o.data); setOption("decky", "overlay_position", o.data).catch(toastErr); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => overlayPreview().catch(toastErr), children: "Ver exemplo na tela" }) })] }))] }), SP_JSX.jsxs(DFL.PanelSection, { title: "Idiomas (\u00E1udio e OCR)", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Idioma original do jogo", description: "Autom\u00E1tico: o \u00E1udio detecta sozinho; no OCR, texto em alfabeto latino \u00E9 tratado como ingl\u00EAs", selectedOption: gameLang, rgOptions: GAME_LANGS.map(([data, label]) => ({ label, data })), onChange: (o) => { setGameLang(o.data); setSourceLang(o.data).catch(toastErr); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Traduzir para (sa\u00EDda)", selectedOption: targetLang, rgOptions: LANGS.map(([data, label]) => ({ label, data })), onChange: (o) => {
                                setTargetLangState(o.data);
                                setTargetLang(o.data).catch(toastErr);
                            } }) })] }), SP_JSX.jsxs(DFL.PanelSection, { title: "\u00C1udio", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: deviceOptions.length > 0 ? (SP_JSX.jsx(DFL.DropdownItem, { label: "Dispositivo", selectedOption: device, rgOptions: deviceOptions, onChange: (o) => setDevice(o.data) })) : (SP_JSX.jsx("div", { style: { fontSize: 12, color: "#f88" }, children: "Nenhum dispositivo de \u00E1udio encontrado. Rode o Diagn\u00F3stico." })) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Modelo Whisper", selectedOption: model, rgOptions: MODELS.map((m) => ({ label: m, data: m })), onChange: (o) => {
                                setModelState(o.data);
                                setModel(o.data).catch(toastErr);
                            } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => {
                                if (!s.running && !device) {
                                    toaster.toast({ title: "GST", body: "Nenhum dispositivo de áudio. Rode o Diagnóstico." });
                                    return;
                                }
                                onToggleCapture();
                            }, children: busy ? "Aguarde..." : s.running ? "Parar captura de áudio" : "Iniciar captura de áudio" }) })] }), SP_JSX.jsxs(DFL.PanelSection, { title: "OCR de tela", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => {
                                if (!s.ocrRunning && regions.length === 0) {
                                    toaster.toast({ title: "OCR", body: "Selecione uma área primeiro" });
                                    return;
                                }
                                onToggleOcr();
                            }, children: s.ocrRunning ? "Parar OCR" : "Iniciar OCR" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Ler s\u00F3 quando houver voz", description: "O \u00E1udio detecta a fala e o OCR traduz a legenda do jogo. Gasta bem menos CPU; n\u00E3o l\u00EA textos sem voz (menus).", checked: voiceOnly, onChange: (v) => { setVoiceOnly(v); setOption("ocr", "trigger", v ? "voice" : "always").catch(toastErr); } }) }), regions.map((r, i) => (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { label: `${r.name}: ${r.x},${r.y} · ${r.w}×${r.h}`, onClick: () => run(async () => {
                                await ocrRemoveRegion(i);
                                await refreshRegions();
                            }), children: "Remover" }) }, i))), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => openRegionPicker(), children: "Selecionar \u00E1rea na tela (toque)" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Ajuste manual", description: "Definir a \u00E1rea com controles deslizantes", checked: editRegion, onChange: setEditRegion }) }), editRegion && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "X", value: rx, min: 0, max: SCREEN_W - 20, step: 10, showValue: true, onChange: (v) => { setRx(v); if (rw > SCREEN_W - v)
                                        setRw(SCREEN_W - v); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "Y", value: ry, min: 0, max: SCREEN_H - 20, step: 10, showValue: true, onChange: (v) => { setRy(v); if (rh > SCREEN_H - v)
                                        setRh(SCREEN_H - v); } }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "Largura", value: rw, min: 20, max: SCREEN_W - rx, step: 10, showValue: true, onChange: setRw }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.SliderField, { label: "Altura", value: rh, min: 20, max: SCREEN_H - ry, step: 10, showValue: true, onChange: setRh }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => run(async () => {
                                        setEditRegion(false);
                                        const r = await ocrAddRegion(`Região ${regions.length + 1}`, rx, ry, rw, rh);
                                        if (!r?.ok)
                                            toaster.toast({ title: "OCR", body: r?.message ?? "erro" });
                                        await refreshRegions();
                                    }), children: "Adicionar regi\u00E3o" }) })] }))] }), SP_JSX.jsxs(DFL.PanelSection, { title: "Ajuda", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { fontSize: 12, opacity: 0.7, textAlign: "center", width: "100%" }, children: "GST \u2013 Game Subtitle Translator \u00B7 Criado por Yggdrasi_Melo" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setShowDonate(!showDonate), children: showDonate ? "Fechar" : "Apoiar o GST (doação voluntária)" }) }), showDonate && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { display: "flex", flexDirection: "column", alignItems: "center", gap: 6, width: "100%", fontSize: 12 }, children: [SP_JSX.jsx("div", { style: { textAlign: "center", opacity: 0.85 }, children: "O GST \u00E9 gratuito. Se ele te ajudou, qualquer valor \u00E9 bem-vindo, mas n\u00E3o \u00E9 obrigat\u00F3rio." }), SP_JSX.jsx("div", { style: { fontWeight: "bold" }, children: "Pix (aponte a c\u00E2mera do banco)" }), SP_JSX.jsx("img", { src: PIX_QR, style: { width: 170, height: 170, imageRendering: "pixelated", borderRadius: 6 } }), SP_JSX.jsxs("div", { children: ["Chave Pix: ", PIX_KEY] }), SP_JSX.jsx("div", { style: { fontWeight: "bold", marginTop: 6 }, children: "PayPal" }), SP_JSX.jsx("div", { children: PAYPAL_EMAIL })] }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => run(async () => {
                                setDiag(["Testando..."]);
                                const d = await diagnose();
                                setDiag(d?.lines ?? ["Sem resposta"]);
                            }), children: "Diagn\u00F3stico" }) }), diag && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Focusable, { onActivate: () => { }, style: { fontSize: 10, fontFamily: "monospace", whiteSpace: "pre-wrap", wordBreak: "break-all" }, children: diag.map((l, i) => (SP_JSX.jsx("div", { style: { color: l.startsWith("ERRO") ? "#f88" : undefined }, children: l }, i))) }) }))] })] }));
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
let pendingShot = null;
async function openRegionPicker(wait = 0) {
    if (wait)
        await new Promise((r) => setTimeout(r, wait));
    try {
        pendingShot = await snapshot();
    }
    catch (e) {
        pendingShot = { ok: false, message: String(e?.message ?? e) };
    }
    DFL.Navigation.CloseSideMenus();
    DFL.Navigation.Navigate(REGION_ROUTE);
}
function RegionPicker() {
    const [img, setImg] = SP_REACT.useState(null);
    const [err, setErr] = SP_REACT.useState(null);
    const [rect, setRect] = SP_REACT.useState(null);
    const start = SP_REACT.useRef(null);
    const box = SP_REACT.useRef(null);
    const [dragging, setDragging] = SP_REACT.useState(false);
    SP_REACT.useEffect(() => {
        const r = pendingShot;
        pendingShot = null;
        if (r?.ok && r.image)
            setImg(r.image);
        else
            setErr(r?.message ?? "Falha ao capturar a tela");
    }, []);
    // nova foto: volta ao jogo, espera ele aparecer, fotografa e reabre
    const load = () => {
        DFL.Navigation.NavigateBack();
        openRegionPicker(900);
    };
    // posição do dedo/mouse em coordenadas da tela do Deck (1280x800)
    const toScreen = (e) => {
        const b = box.current.getBoundingClientRect();
        return {
            x: Math.max(0, Math.min(SCREEN_W, ((e.clientX - b.left) / b.width) * SCREEN_W)),
            y: Math.max(0, Math.min(SCREEN_H, ((e.clientY - b.top) / b.height) * SCREEN_H)),
        };
    };
    const onDown = (e) => {
        e.target.setPointerCapture?.(e.pointerId);
        start.current = toScreen(e);
        setDragging(true);
        setRect({ ...start.current, w: 0, h: 0 });
    };
    const onMove = (e) => {
        if (!start.current)
            return;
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
            const r = await ocrAddRegion(`Região ${regions.length + 1}`, Math.round(rect.x), Math.round(rect.y), Math.round(rect.w), Math.round(rect.h));
            toaster.toast({ title: "OCR", body: r?.ok ? "Área salva. Inicie o OCR no menu." : r?.message ?? "erro" });
            if (r?.ok)
                DFL.Navigation.NavigateBack();
        }
        catch (e) {
            toastErr(e);
        }
    };
    const pct = (v, t) => `${(v / t) * 100}%`;
    // diálogos costumam ficar embaixo: barra em cima, a não ser que a área marcada esteja lá
    const barOnTop = !rect || rect.y + rect.h / 2 > SCREEN_H * 0.45;
    return (SP_JSX.jsxs("div", { style: { position: "fixed", inset: 0, zIndex: 9999, background: "#000", color: "#fff" }, children: [SP_JSX.jsxs("div", { ref: box, onPointerDown: onDown, onPointerMove: onMove, onPointerUp: onUp, onPointerCancel: onUp, style: { position: "absolute", inset: 0, touchAction: "none", userSelect: "none" }, children: [img && SP_JSX.jsx("img", { src: img, draggable: false, style: { width: "100%", height: "100%", display: "block", pointerEvents: "none" } }), img && !rect && (SP_JSX.jsx("div", { style: { position: "absolute", top: "42%", left: 0, right: 0, textAlign: "center", fontSize: 20,
                            textShadow: "0 0 6px #000, 0 0 3px #000", pointerEvents: "none" }, children: "Arraste o dedo (ou o trackpad) sobre a \u00E1rea onde aparece o texto do jogo" })), rect && (SP_JSX.jsx("div", { style: { position: "absolute", left: pct(rect.x, SCREEN_W), top: pct(rect.y, SCREEN_H),
                            width: pct(rect.w, SCREEN_W), height: pct(rect.h, SCREEN_H), border: "3px solid #1a9fff",
                            background: "rgba(26,159,255,0.15)", boxShadow: "0 0 0 9999px rgba(0,0,0,0.45)", pointerEvents: "none" }, children: SP_JSX.jsxs("div", { style: { position: "absolute", top: -26, left: 0, fontSize: 14, background: "#1a9fff", padding: "2px 6px", borderRadius: 4 }, children: [Math.round(rect.w), " \u00D7 ", Math.round(rect.h)] }) })), !img && !err && (SP_JSX.jsxs("div", { style: { position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 10 }, children: [SP_JSX.jsx(DFL.Spinner, { style: { width: 28, height: 28 } }), " Capturando a tela do jogo..."] })), err && (SP_JSX.jsx("div", { style: { position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18, padding: 40, textAlign: "center" }, children: err }))] }), SP_JSX.jsxs(DFL.Focusable, { "flow-children": "horizontal", onCancelButton: () => DFL.Navigation.NavigateBack(), style: {
                    position: "absolute", left: "50%", transform: "translateX(-50%)",
                    ...(barOnTop ? { top: 12 } : { bottom: 12 }),
                    display: dragging ? "none" : "flex", gap: 12, padding: 8, borderRadius: 10,
                    background: "rgba(0,0,0,0.6)",
                }, children: [SP_JSX.jsx(DFL.DialogButton, { style: { width: 170, minWidth: 0 }, onClick: save, children: "Salvar \u00E1rea" }), SP_JSX.jsx(DFL.DialogButton, { style: { width: 170, minWidth: 0 }, onClick: load, children: "Nova foto" }), SP_JSX.jsx(DFL.DialogButton, { style: { width: 170, minWidth: 0 }, onClick: () => DFL.Navigation.NavigateBack(), children: "Cancelar" })] })] }));
}
var index = definePlugin(() => {
    routerHook.addRoute(REGION_ROUTE, RegionPicker, { exact: true });
    const onStatus = addEventListener("gst_status", (d) => {
        live.status = d?.message ?? "";
        live.running = d?.status === "running";
        if (typeof d?.ocr_running === "boolean")
            live.ocrRunning = d.ocr_running;
        notify();
    });
    const onSub = addEventListener("gst_subtitle", (d) => {
        live.subtitle = d?.text ?? "";
        notify();
        if (live.mode === "toast" && live.subtitle) {
            toaster.toast({ title: "GST", body: live.subtitle, duration: 4000, playSound: false, showToast: true });
        }
    });
    const onLang = addEventListener("gst_language", (d) => {
        live.lang = d?.lang ?? "";
        notify();
    });
    const onErr = addEventListener("gst_error", (d) => {
        toaster.toast({ title: "GST erro", body: String(d?.message ?? "").slice(0, 200) });
    });
    return {
        name: "GST",
        titleView: SP_JSX.jsx("div", { className: DFL.staticClasses.Title, children: "Game Subtitle Translator" }),
        content: SP_JSX.jsx(Content, {}),
        icon: SP_JSX.jsx(FaClosedCaptioning, {}),
        onDismount() {
            routerHook.removeRoute(REGION_ROUTE);
            removeEventListener("gst_status", onStatus);
            removeEventListener("gst_subtitle", onSub);
            removeEventListener("gst_language", onLang);
            removeEventListener("gst_error", onErr);
        },
    };
});

export { index as default };
//# sourceMappingURL=index.js.map
