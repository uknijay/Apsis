import { useEffect, useRef, useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import type RFB from "@novnc/novnc";

const presets = {
  Balanced: { quality: 8, compression: 2, hint: "Clear text and images for everyday work." },
  Detail: { quality: 9, compression: 1, hint: "Highest image quality. Uses more bandwidth." },
  Responsive: { quality: 6, compression: 1, hint: "Less encoding work for scrolling and motion." },
  "Data saver": { quality: 4, compression: 6, hint: "Smaller transfers for limited connections." },
};
type Profile = keyof typeof presets;
type Sizing = "auto" | "fit" | "actual";
type Options = { profile: Profile; sizing: Sizing };
const storageKey = "apsis.stream.v1";
const defaults: Options = {profile: "Balanced", sizing: "auto"};

export function readStream(): Options {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
    if (saved && typeof saved.profile === "string" && Object.hasOwn(presets, saved.profile)
        && ["auto","fit","actual"].includes(saved.sizing)) return saved;
  } catch { /* Storage can be unavailable in a private window. */ }
  return defaults;
}

export function configure(r: RFB, options: Options) {
  const {quality, compression} = presets[options.profile];
  r.qualityLevel = quality;
  r.compressionLevel = compression;
  const resize = options.sizing === "auto";
  const scale = options.sizing !== "actual";
  if (r.resizeSession !== resize) r.resizeSession = resize;
  if (r.scaleViewport !== scale) r.scaleViewport = scale;
}

export function Stream({options, change, resolution}: {
  options: Options; change: (options: Options) => void; resolution: string;
}) {
  const [open, toggle] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => {
      if (!panel.current?.contains(e.target as Node) && !trigger.current?.contains(e.target as Node)) toggle(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopImmediatePropagation();
        e.preventDefault();
        toggle(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener("pointerdown", close, true);
    document.addEventListener("keydown", escape, true);
    return () => {
      document.removeEventListener("pointerdown", close, true);
      document.removeEventListener("keydown", escape, true);
    };
  }, [open]);
  function apply(value: Options) {
    change(value);
    try { localStorage.setItem(storageKey, JSON.stringify(value)); } catch { /* Session only. */ }
  }
  return <>
    <button ref={trigger} aria-expanded={open} onClick={() => toggle(!open)} aria-label="Stream settings" title="Stream settings">
      <SlidersHorizontal /> Stream
    </button>
    {open && <div ref={panel} className="stream-panel" role="group" aria-label="Display and stream">
      <div><strong>Stream settings</strong><button aria-label="Close settings" onClick={() => {toggle(false); trigger.current?.focus();}}><X /></button></div>
      <label>Image quality<select value={options.profile} onChange={e => apply({...options, profile:e.target.value as Profile})}>
        {Object.keys(presets).map(key => <option key={key}>{key}</option>)}
      </select></label>
      <p>{presets[options.profile].hint}</p>
      <label>Desktop size<select value={options.sizing} onChange={e => apply({...options, sizing:e.target.value as Sizing})}>
        <option value="auto">Match window</option>
        <option value="fit">Fit existing resolution</option>
        <option value="actual">Original pixels (1:1)</option>
      </select></label>
      <p>{options.sizing === "actual" ? "Scroll inside the desktop to see the edges." : options.sizing === "fit" ? "Scale the image without resizing the remote desktop." : "Resize the remote desktop with your window."}</p>
      <div><small>{resolution || "Waiting for desktop"}</small><button onClick={() => apply(defaults)}>Reset</button></div>
    </div>}
  </>;
}
