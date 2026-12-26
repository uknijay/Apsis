import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { ComputerProfile } from "./ComputerLibrary";

type Save = { id: string; committed_at: string; removal: string | null; current: boolean };
type Props = { computer: ComputerProfile; close: () => void; changed: (deleted: boolean) => void;
  request: (path: string, body?: object) => Promise<any> };

export function SaveHistory({ computer, close, changed, request }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [rows, set] = useState<Save[]>();
  const [target, choose] = useState<Save | "computer">();
  const [text, type] = useState("");
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const [version, reload] = useState(0);
  const route = "/computers/" + encodeURIComponent(computer.id);
  const phrase = "DELETE " + computer.name;
  const inactive = ["stopped","interrupted","failed"].includes(computer.state);
  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let active = true, timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const items: Save[] = await request(route + "/saves");
        if (!active) return;
        set(items);
        if (items.some(item => item.removal === "pending")) timer = setTimeout(load, 1800);
      } catch { if (active) warn("Could not refresh saves. Reopen this window to retry."); }
    }
    load();
    return () => { active = false; clearTimeout(timer); };
  }, [route, version, request]);
  async function remove() {
    if (!target || busy || text !== phrase) return;
    lock(true); warn("");
    try {
      const result = await request(route + "/remove", { confirm: text, ...(target === "computer"
        ? { kind: "computer" } : { kind: "save", snapshot: target.id, current: target.current }) });
      changed(!!result.deleted);
      if (result.deleted) close();
      else { set(undefined); choose(undefined); type(""); reload(v => v + 1); }
    } catch (e) { warn((e as Error).message); }
    finally { lock(false); }
  }
  return <dialog className="history" ref={dialog} aria-labelledby="history-heading"
    onCancel={event => busy ? event.preventDefault() : close()}>
    <div className="library-head"><strong id="history-heading">{computer.name}</strong>
      <button disabled={busy} aria-label="Close history" onClick={close}><X /></button></div>
    {target ? <>
      <h2>Delete {target === "computer" ? "computer" : "save"} permanently?</h2>
      <p>{target === "computer" ? "This removes the archived computer from your library."
        : new Date(target.committed_at).toLocaleString() + " · Google Drive"}</p>
      {target !== "computer" && target.current && <p>The next launch will use the previous available save or start clean if none remain.</p>}
      <p>Export anything you need first. This action cannot be undone.</p>
      <label>Type <b>{phrase}</b> to confirm<input autoComplete="off" value={text} onChange={e => type(e.target.value)} /></label>
      <div className="library-head"><button disabled={busy} onClick={() => {choose(undefined);type("");warn("");}}>Cancel</button>
        <button className="danger" disabled={busy || text !== phrase} onClick={remove}>Delete permanently</button></div>
    </> : <>
      <h2>Saved versions</h2>
      {!inactive && <p>Stop the computer to delete saves.</p>}
      {!rows ? <p>Loading saves…</p> : !rows.length ? <p>No saved versions.</p> : rows.map(row =>
        <div className="save-row" key={row.id}><span>{new Date(row.committed_at).toLocaleString()}
          <small>{row.removal === "failed" ? "Deletion failed · Check storage access" : row.removal === "pending" ? "Deleting…" : row.current ? "Next launch" : "Earlier save"} · {row.id.slice(0,8)}</small></span>
          <button disabled={!inactive || row.removal === "pending"} onClick={() => choose(row)}>{row.removal === "failed" ? "Retry" : "Delete"}</button></div>)}
      {computer.archived_at && <><p>Delete each save separately before removing this archived computer.</p>
        <button className="danger" disabled={!inactive || rows?.length !== 0} onClick={() => choose("computer")}>Delete computer</button></>}
    </>}
    {error && <p role="alert">{error}</p>}
  </dialog>;
}
