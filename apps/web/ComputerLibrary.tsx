import { McpSetup } from "./McpSetup";
import { useState } from "react";
import { Archive, Cloud, Plus, Settings2, Undo2, X } from "lucide-react";

export const accelerators = ["CPU", "T4", "L4", "G4", "A100", "H100"] as const;

export type ComputerProfile = {
  id: string;
  name: string;
  provider: "colab";
  accelerator: string | null;
  state: string;
  archived_at?: string | null;
  terminal_access?: boolean;
  temporary?: boolean;
  launch_supported: boolean;
};

type Props = {
  computers: ComputerProfile[];
  selected: string;
  busy: boolean;
  manage: (c: ComputerProfile) => void;
  onSelect: (id: string) => void;
  onCreate: (name: string, provider: ComputerProfile["provider"], accelerator: string, temporary: boolean) => Promise<boolean>;
  change: (id: string, action: "edit" | "archive" | "restore", body?: object) => Promise<boolean>;
};

export function ComputerLibrary({ computers, selected, busy, manage, onSelect, onCreate, change }: Props) {
  const [panel, open] = useState<"new" | "edit" | "archive" | null>(null);

  const active = computers.find(c => c.id === selected);
  const inactive = !!active && ["stopped", "interrupted", "failed"].includes(active.state);
  const archived = computers.filter(c => c.archived_at);
  const creating = panel === "new";

  return <nav className="library" aria-label="Computer library">
    <div className="library-head"><h2>Computers</h2>
      <button aria-label="New computer" title="New computer" disabled={busy} onClick={() => open("new")}><Plus /></button>
    </div>
    <div className="machines">
      {computers.filter(c => !c.archived_at).map(c =>
        <button key={c.id} aria-current={selected === c.id} disabled={busy} onClick={() => { open(null); onSelect(c.id); }}>
          <Cloud />
          <span>{c.name}<small>{"Colab · " + c.accelerator + (c.temporary ? " · Temporary" : "")}</small></span>
        </button>)}
    </div>
    {active && <button disabled={busy} aria-expanded={panel === "edit"} onClick={() => open(panel === "edit" ? null : "edit")}><Settings2 />Computer settings</button>}
    {panel && <div className="editor" key={panel + selected}>
      <div className="library-head"><strong>{creating ? "New computer" : panel === "edit" ? "Settings" : "Archive computer?"}</strong>
        <button aria-label="Close" disabled={busy} onClick={() => open(null)}><X /></button>
      </div>
      {panel === "archive" && active ? <>
        <p>Hide {active.name} from your library. You can restore it with its saves at any time.</p>
        <button disabled={busy} onClick={async () => { if (await change(selected, "archive")) open(null); }}>Confirm archive</button>
      </> : <form onSubmit={async e => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const name = String(data.get("name")).trim();
        const accelerator = data.get("accelerator");
        if (creating ? await onCreate(name, "colab", String(accelerator ?? "CPU"), data.get("mode") === "temporary")
          : await change(selected, "edit", { name, terminal_access: data.has("terminal_access"), ...(accelerator && accelerator !== active?.accelerator ? { accelerator } : {}) })) open(null);
      }}>
        <label>Name<input name="name" required pattern=".*\S.*" maxLength={80} defaultValue={creating ? "" : active?.name} /></label>
        <label>Hardware<select name="accelerator" disabled={!creating && !inactive} defaultValue={creating ? "CPU" : active?.accelerator ?? "CPU"}>
          {accelerators.map(a => <option key={a}>{a}</option>)}
        </select>{!creating && !inactive && <small>Stop to change hardware.</small>}</label>
        {creating && <label>Storage<select name="mode">
          <option value="persistent">Google Drive</option><option value="temporary">Temporary</option>
        </select></label>}
        {!creating && active && <label className="terminal-permission">
          <span><input type="checkbox" name="terminal_access" defaultChecked={active.terminal_access} /> Allow local MCP terminals</span>
          <small>Connected AI clients can run commands and change files as your desktop user. Turn off and save to disconnect.</small>
        </label>}
        {!creating && active && <McpSetup enabled={!!active.terminal_access} />}
        {creating && <small>Temporary sessions discard all files on stop.</small>}
        <button className="primary" disabled={busy}>{creating ? "Create computer" : "Save changes"}</button>
        {!creating && active && !active.temporary && <button type="button" disabled={busy} onClick={() => manage(active)}>Manage saves</button>}
        {!creating && selected !== "local" && <button type="button" disabled={busy || !inactive} onClick={() => open("archive")}><Archive />Archive computer</button>}
      </form>}
    </div>}
    {archived.length > 0 && <details><summary>Archived ({archived.length})</summary>
      {archived.map(c => <div key={c.id}><button disabled={busy} onClick={async () => { if (await change(c.id, "restore")) open(null); }}><Undo2 />Restore {c.name}</button><button disabled={busy} onClick={() => manage(c)}>Manage or delete</button></div>)}
    </details>}
  </nav>;
}
