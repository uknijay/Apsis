import { configure, readStream, Stream } from "./Stream";
import { Activity } from "./Activity";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  Maximize,
  LogOut,
  Play,
  Save,
  Square,
  RotateCw,
  LockKeyhole,
  Layers,
  HardDrive,

  Clipboard,
  Expand,
  Minimize,
} from "lucide-react";
import "@fontsource-variable/inter";
import "@fontsource-variable/space-grotesk";
import "./style.css";
import { SaveHistory } from "./SaveHistory";
import { Orbit } from "./Orbit";
import { ComputerLibrary, type ComputerProfile } from "./ComputerLibrary";

type Station = ComputerProfile & {
  capture_limit?: number | null;
  usage?: {remaining:number;rate:number} | null;
  snapshot_supported?: boolean;
  state: string;
  generation: number;
  snapshot: string | null;
  saved_at: string | null;
  error: string | null;
  operation: string | null;
};
async function request(route: string, body?: object, method = "POST") {
  const r = await fetch(
    "/api/v1" + route,
    body
      ? {
          method,
          headers: {
            "Content-Type": "application/json",
            "Idempotency-Key": crypto.randomUUID(),
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Object.assign(
      new Error(data.detail || "Control service unavailable"),
      { status: r.status },
    );
  return data;
}
function Brand({ onDark = false }: { onDark?: boolean }) {
  return (
    <img
      className="brand"
      src={onDark ? "/brand/logo-light.svg" : "/brand/logo.svg"}
      alt="Apsis"
      width="150"
      height="50"
    />
  );
}
function Desktop({ generation, path, computerId }: { generation: number; path: string; computerId: string }) {
  const host = useRef<HTMLDivElement>(null),
    section = useRef<HTMLElement>(null);
  const [attempt, retry] = useState(0),
    [status, set] = useState("Connecting"),
    [options, change] = useState(readStream),
    [resolution, report] = useState(""),
    [windowFill, setWindowFill] = useState(false),
    [clipboardEnabled, setClipboardEnabled] = useState(false),
    [clipboardText, setClipboardText] = useState(""),
    [clipboardNotice, setClipboardNotice] = useState(""),
    [fullscreenNotice, setFullscreenNotice] = useState("");
  const client = useRef<import("@novnc/novnc").default | null>(null);
  const currentOptions = useRef(options);
  useEffect(() => {
    currentOptions.current = options;
    if (client.current) configure(client.current, options);
  }, [options]);
  const clipOptIn = useRef(false);
  clipOptIn.current = clipboardEnabled;
  useEffect(() => {
    let active = true;
    set("Connecting");
    report("");
    let observer: MutationObserver | undefined;
    async function connect() {
      const { default: RFB } = await import("@novnc/novnc");
      await request(path + "/desktop-ticket", {});
      if (!active || !host.current) return;
      const r = new RFB(host.current, "wss://" + location.host + "/desktop/" + encodeURIComponent(computerId));
      client.current = r;
      configure(r, currentOptions.current);
      const canvas = host.current.querySelector("canvas");
      if (canvas) {
        const update = () => report(`${canvas.width} × ${canvas.height} px`);
        observer = new MutationObserver(update);
        observer.observe(canvas, {attributeFilter: ["width", "height"]});
        update();
      }
      r.addEventListener("connect", () => {
        if (active) {
          set("Connected");
          r.focus();
        }
      });
      r.addEventListener("disconnect", () => {
        if (active) set("Disconnected");
      });
      r.addEventListener("clipboard", (event) => {
        if (active && clipOptIn.current) {
          const text = (event as CustomEvent<{ text: string }>).detail?.text ?? "";
          setClipboardText(text);
          navigator.clipboard?.writeText(text).catch(() => {
            if (active) setClipboardNotice("Use Copy to transfer remote text.");
          });
        }
      });
    }
    connect().catch(() => {
      if (active) set("Disconnected");
    });
    return () => {
      active = false;
      observer?.disconnect();
      client.current?.disconnect();
      client.current = null;
    };
  }, [generation, attempt, path, computerId]);
  useEffect(() => {
    if (!windowFill) return;
    const onEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !document.fullscreenElement) {
        setWindowFill(false);
      }
    };
    window.addEventListener("keydown", onEscape);
    return () => window.removeEventListener("keydown", onEscape);
  }, [windowFill]);

  async function copyRemote() {
    try {
      await navigator.clipboard.writeText(clipboardText);
      setClipboardNotice("Remote text copied");
    } catch {
      setClipboardNotice("Clipboard access denied. Allow clipboard access in your browser.");
    }
  }

  async function pasteRemote() {
    try {
      const text = await navigator.clipboard.readText();
      client.current?.clipboardPasteFrom(text);
      client.current?.focus();
      setClipboardNotice("Clipboard sent. Paste in the Linux app.");
    } catch {
      setClipboardNotice("Clipboard access denied. Allow clipboard access in your browser.");
    }
  }

  return (
    <section className={`viewer${windowFill ? " window-fill" : ""}`} ref={section}>
      <div className="tools">
        <span>{status}</span>
        <button onClick={() => retry((a) => a + 1)}>
          <RotateCw />
          Reconnect
        </button>
        <Stream options={options} change={change} resolution={resolution} />
        <label className="clip-toggle">
          <input type="checkbox" checked={clipboardEnabled} onChange={(event) => {
            setClipboardEnabled(event.target.checked);
            setClipboardText("");
            setClipboardNotice("");
          }} />
          Shared clipboard
        </label>
        <button aria-label="Copy remote clipboard" disabled={!clipboardEnabled || status !== "Connected" || !clipboardText} onClick={copyRemote}><Clipboard /> Copy</button>
        <button aria-label="Paste to remote desktop" disabled={!clipboardEnabled || status !== "Connected"} onClick={pasteRemote}><Clipboard /> Paste</button>
        <button aria-label={windowFill ? "Exit fill window" : "Fill window"} title={windowFill ? "Exit fill window" : "Fill browser window"} onClick={() => setWindowFill(value => !value)}>
          {windowFill ? <Minimize /> : <Expand />} {windowFill ? "Exit fill" : "Fill window"}
        </button>
        <button
          aria-label="Native fullscreen"
          title="Native fullscreen"
          onClick={async () => {
            setFullscreenNotice("");
            try {
              if (document.fullscreenElement) await document.exitFullscreen();
              else await section.current?.requestFullscreen();
            } catch {
              setFullscreenNotice("Native fullscreen is unavailable in this browser. Use Fill window instead.");
            }
          }}
        >
          <Maximize />
        </button>
      </div>
      {fullscreenNotice && <div className="clipboard-notice" role="status">{fullscreenNotice}</div>}
      {clipboardEnabled && clipboardNotice && <div className="clipboard-notice" role="status">{clipboardNotice}</div>}
      {status === "Connecting" && <div className="desktop-connecting"><Orbit /><span>Connecting to desktop</span></div>}
      <div className="screen" data-sizing={options.sizing} ref={host} onPaste={(event) => {
        if (!clipboardEnabled || !client.current) return;
        client.current.clipboardPasteFrom(event.clipboardData.getData("text/plain"));
      }} />
    </section>
  );
}
function App() {
  const [station, update] = useState<Station | null>(),
    [error, warn] = useState(""),
    [busy, setBusy] = useState(false);
  const [offline, down] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [googleError, setGoogleError] = useState(() =>
    new URLSearchParams(location.search).get("auth_error") === "google"
      ? "Google sign-in failed. Please try again or use your owner password."
      : "",
  );
  const epoch = useRef(0);
  const [selected, select] = useState("local");
  const [history, manage] = useState<ComputerProfile>();
  const [computers, setComputers] = useState<ComputerProfile[]>([]);
  const path = "/computers/" + encodeURIComponent(selected);
  useEffect(() => {
    const url = new URL(location.href);
    if (url.searchParams.get("auth_error") === "google") {
      url.searchParams.delete("auth_error");
      window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    }
  }, []);
  useEffect(() => {
    if (station !== null) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function loadConfig() {
      try {
        const config = await request("/auth/config");
        if (active) setGoogleEnabled(config.google_enabled === true);
      } catch {
        if (active) timer = setTimeout(loadConfig, 3500);
      }
    }
    loadConfig();
    return () => { active = false; clearTimeout(timer); };
  }, [station]);
  async function sync() {
    const id = ++epoch.current;
    try {
      const data = await request(path);
      if (epoch.current !== id) return;
      if (data.archived_at) {
        select("local");
        return;
      }
      update(data);
      down(false);
    } catch (e) {
      if (epoch.current !== id) return;
      if ((e as { status: number }).status === 401) update(null);
      else down(true);
    }
  }
  useEffect(() => {
    sync();
  }, [selected]);
  useEffect(() => {
    if (station === null && !offline) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const schedule = () => {
      timer = setTimeout(async () => {
        await sync();
        if (live) schedule();
      }, station?.operation ? 1100 : 3500);
    };
    schedule();
    return () => { live = false; clearTimeout(timer); };
  }, [station, offline, selected]);
  const signedIn = !!station;
  useEffect(() => {
    if (!signedIn) return;
    let active = true;
    request("/computers?include_archived=true").then(data => {
      if (active) setComputers(data.computers);
    }).catch(() => {
      if (active) warn("Could not load the computer library. Refresh to try again.");
    });
    return () => { active = false; };
  }, [signedIn, selected]);
  async function createComputer(name: string, provider: ComputerProfile["provider"], accelerator: string, temporary: boolean) {
    setBusy(true);
    warn("");
    try {
      const computer: Station = await request("/computers", { name, provider, accelerator, temporary });
      setComputers(list => [...list, computer]);
      select(computer.id);
      return true;
    } catch (problem) {
      warn((problem as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  async function change(id: string, action: "archive" | "restore" | "edit", body = {}) {
    setBusy(true);
    warn("");
    try {
      const route = "/computers/" + encodeURIComponent(id);
      const computer: Station = await request(action === "edit" ? route : route + "/" + action,
        body, action === "edit" ? "PATCH" : "POST");
      setComputers(list => list.map(item => item.id === id ? computer : item));
      if (action === "edit") await sync();
      else select(action === "archive" ? "local" : id);
      return true;
    } catch (problem) {
      warn((problem as Error).message);
      return false;
    } finally { setBusy(false); }
  }
  async function act(route: string, body = {}) {
    ++epoch.current;
    setBusy(true);
    warn("");
    try {
      await request(route, body);
      await sync();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const message = (offline || error) && (
    <p role="alert">{offline ? "Control service offline. Retrying…" : error}</p>
  );
  if (station === undefined) return <main>{message || "Connecting…"}</main>;
  if (!station)
    return (
      <div className="entry">
        <aside>
          <Brand onDark />
          <Orbit />
          <p className="tagline">Remote power.<br /><span>Local control.</span></p>
        </aside>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setGoogleError("");
            act("/login", {
              password: new FormData(e.currentTarget).get("password"),
            });
          }}
        >
          <h1>Sign in</h1>
          <p>Access your private computers.</p>
          {googleEnabled && <>
            <button type="button" className="google-signin" disabled={busy} onClick={() => location.assign("/api/v1/auth/google")}>
              Continue with Google
            </button>
            <div className="signin-divider">or use your owner password</div>
          </>}
          <label htmlFor="password">Owner password</label>
          <input
            type="password"
            name="password"
            id="password"
            autoComplete="current-password"
            required
          />
          {message}
          {googleError && <p role="alert">{googleError}</p>}
          <button className="primary" disabled={busy}>
            Sign in <ArrowRight />
          </button>
          <small>
            <LockKeyhole />
            Single-owner installation
          </small>
        </form>
      </div>
    );
  const { state, snapshot, saved_at, generation } = station;
  const companionOffline = station.launch_supported === false;
  const switching = selected !== station.id;
  const ready = state === "ready",
    locked = busy || offline || companionOffline || switching || !!station.operation;
  const activity = station.operation && <Activity key={station.operation} id={station.operation}
    launch={state === "starting"} cloud restore={!!snapshot} />;
  const labels: Record<string, string> = {
    ready: "Ready", stopped: "Stopped", starting: "Starting", saving: "Saving",
    stopping: "Stopping", interrupted: "Interrupted", failed: "Failed",
  };
  return (
    <>
      <header>
        <Brand />
        <button onClick={() => act("/logout")}>
          <LogOut />
          Sign out
        </button>
      </header>
      <main className="console">
        <ComputerLibrary
          computers={computers.length ? computers.map(c => c.id === station.id && !switching ? station : c) : [station]}
          selected={selected}
          onSelect={id => { ++epoch.current; warn(""); select(id); }}
          onCreate={createComputer}
          manage={manage}
          busy={busy || switching}
          change={change}
        />
        {history && <SaveHistory computer={history} close={() => manage(undefined)} request={request}
          changed={deleted => { if (deleted) setComputers(list => list.filter(c => c.id !== history.id)); else void sync(); }} />}
        <div className="workspace">
        {switching ? <p role="status">Loading computer…</p> : <>
        <div className="row">
          <h1>{station.name}</h1>
          <span className={"state " + state} role="status">
            {station.launch_supported === false ? "Unavailable" : labels[state] ?? "Checking status"}
          </span>
          {ready && (
            <div className="actions">
              {station.snapshot_supported !== false && <button disabled={locked} onClick={() => act(path + "/snapshot")}><Save /> Snapshot</button>}
              <button
                className="primary"
                disabled={locked}
                onClick={() => {
                  if (station.snapshot_supported === false) {
                    if (window.confirm("Stop this Colab desktop without saving its files?")) act(path + "/stop", { discard: true });
                  } else act(path + "/stop");
                }}
              >
                <Square />
                {companionOffline ? "Companion offline" : station.snapshot_supported === false ? "Stop without saving" : "Save & stop"}
              </button>
            </div>
          )}
        </div>
        <div className="compute"><span>Colab account</span>
          {station.usage ? <><span><b>{station.usage.remaining.toFixed(2)}</b> CU left</span>
          <span><b>{station.usage.rate.toFixed(2)}</b> CU/hour across all sessions</span></> : <span>Usage unavailable</span>}</div>
          {message}
        {station.error && (
          <p role="alert">
            Last operation failed ({station.error}). Check the runtime and
            backup storage before retrying.
          </p>
        )}
        {station.snapshot_supported && station.capture_limit != null && station.capture_limit < 512 * 1024**2 &&
          <p role="status">Low disk space on the host. Current save limit is about {Math.floor(station.capture_limit / 1024**2)} MiB before compression, including file overhead. Free host space before saving larger projects.</p>}
        {!companionOffline && station.snapshot_supported === false && ready && (
          <p role="status">Temporary Colab desktop. Files will be lost when its runtime stops.</p>
        )}
        {ready ? (
          <>
            {activity && <div className="snapshot-progress">{activity}</div>}
            <Desktop key={station.id} generation={generation} path={path} computerId={station.id} />
          </>
        ) : (
          <section className="idle" data-busy={!!station.operation}>
            <Orbit />
            <div className="launch-status">
              <span className="hardware">{station.temporary ? "Temporary" : "Google Colab"} · {station.accelerator}</span>
              <h2 role="status">
                {
                  {
                    stopped: station.launch_supported === false ? "Colab launch unavailable" : snapshot ? "Ready to resume" : "Ready to launch",
                    interrupted: "Runtime interrupted",
                    saving: "Saving and verifying…",
                    stopping: "Closing session",
                    starting: "Starting " + station.name,
                    failed: "Start failed",
                    unknown: "Checking runtime…",
                  }[state]
                }
              </h2>
              {activity}
              {station.launch_supported === false && (
                <p>This computer’s hardware preference is saved. The Colab companion is offline.</p>
              )}
              {station.launch_supported !== false && ["stopped", "interrupted", "failed"].includes(state) && (
                <>
                  <p>
                    {snapshot
                      ? "Restore your last verified save from Drive."
                      : "Launch a fresh desktop on Colab with " + station.accelerator + "."}
                  </p>
                  <button
                    disabled={locked}
                    className="primary"
                    onClick={() => act(path + "/start")}
                  >
                    <Play />
                    Start workstation
                  </button>
                </>
              )}
            </div>
          </section>
        )}
        <footer>
          <div>
            <HardDrive />
            <div title={generation ? "Runtime ID " + generation : undefined}>
              <small>Runtime</small>{`Google Colab · ${station.accelerator ?? "CPU"}`}{" "}

            </div>
          </div>
          <div>
            <Layers />
            <div>
              <small>Last verified snapshot</small>
              {saved_at ? (
                <time title={snapshot || ""}>
                  {new Date(saved_at).toLocaleString()}
                </time>
              ) : (
                "No snapshot yet"
              )}
            </div>
          </div>
          <p>
            {station.temporary ? "Temporary computer · Each launch starts clean. Stopping discards all files." : companionOffline
                ? "Backup status unavailable. Reconnect the Colab companion to check Drive access."
                : station.snapshot_supported === false
                  ? "Drive backup is unavailable. Copy your files elsewhere before stopping."
                  : "Drive saves files, settings and tools in /home/apsis. System packages and running apps are excluded."}
          </p>
        </footer>
        </>}
        </div>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
