import { useEffect, useState } from "react";
import { Check, Circle, LoaderCircle } from "lucide-react";

const labels: Record<string, string> = {
  queued: "Waiting for the worker", provisioning: "Preparing the runtime",
  allocating: "Requesting Colab hardware", bootstrap: "Installing the desktop and browser",
  downloading: "Downloading the Drive backup", restoring: "Restoring and verifying files",
  connecting: "Connecting the desktop", saving: "Preparing your save",
  capturing: "Collecting workspace files", uploading: "Uploading and verifying on Drive",
  stopping: "Stopping the runtime", complete: "Complete", failed: "Operation failed",
};

export function Activity({ id, launch, cloud, restore }: {
  id: string; launch: boolean; cloud: boolean; restore: boolean;
}) {
  const [info, set] = useState<{stage: string; elapsed: number}>();
  const [stale, mark] = useState(false);
  useEffect(() => {
    let live = true;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const response = await fetch("/api/v1/operations/" + encodeURIComponent(id), {signal: controller.signal});
        if (!response.ok) throw Error();
        const data = await response.json();
        if (live) { set(data); mark(false); }
      } catch { if (live) mark(true); }
      if (live) timer = setTimeout(poll, 1200);
    }
    poll();
    return () => { live = false; clearTimeout(timer); controller.abort(); };
  }, [id]);
  const stage = info?.stage ?? "queued";
  const phases = ["allocating", "bootstrap", ...(restore ? ["downloading", "restoring"] : []), "connecting"];
  const current = phases.indexOf(stage);
  const elapsed = info?.elapsed ?? 0;
  return <div className="activity">
    <div role="status">{stale ? "Reconnecting to status service…" : labels[stage] ?? "Checking progress"}</div>
    <time>{Math.floor(elapsed / 60)}m {String(elapsed % 60).padStart(2, "0")}s elapsed</time>
    {launch && cloud && <ol>{phases.map((phase, i) => {
      const Icon = i < current ? Check : i === current ? LoaderCircle : Circle;
      return <li key={phase} aria-current={i === current ? "step" : undefined}><Icon size={15} />{labels[phase]}</li>;
    })}</ol>}
  </div>;
}
