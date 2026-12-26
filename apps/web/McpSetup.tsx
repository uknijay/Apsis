import { useState } from "react";
import { Check, Copy, ExternalLink, Terminal } from "lucide-react";

const command = "./infra/apsis-mcp --codex";
const prompt = `Help me connect this local agent to Apsis. Locate my existing Apsis checkout or ask me for its path. Read docs/terminal-mcp.md and check whether the apsis MCP server is already registered with this client. If needed, run ./infra/apsis-mcp --install in the checkout and register its absolute infra/apsis-mcp path as a local stdio server. For Codex, use ./infra/apsis-mcp --codex instead. Preserve existing configuration and never request passwords or open a network port. Explain if I need to restart the client. Once connected, use list_computers and ask which ready computer I want to test. Only after I choose, open a terminal, run pwd and whoami, report the results and close it. Do not launch compute or change desktop files.`;

export function McpSetup({ enabled }: { enabled: boolean }) {
  const [copied, setCopied] = useState("");
  const [manual, setManual] = useState("");
  async function copy(value: string) {
    setManual("");
    setCopied("");
    try {
      await navigator.clipboard.writeText(value);
      setCopied(value);
    } catch {
      setManual(value);
    }
  }
  return <details className="mcp-setup" open={enabled}>
    <summary><Terminal size={16}/> Connect an agent</summary>
    <p>{enabled ? "Open a local agent in your Apsis folder and paste this setup prompt." :
      "Check the box above and save changes to grant access. You can set up your local agent first."}</p>
    {[[prompt, "Copy setup prompt"], [command, "Copy Codex command"]].map(([value, label]) =>
      <button key={label} type="button" onClick={() => copy(value)}>
        {copied === value ? <Check size={15}/> : <Copy size={15}/>}
        {copied === value ? "Copied" : label}
      </button>)}
    <span role="status" className="mcp-status">{manual && "Select and copy the text below."}</span>
    {manual && <textarea aria-label="Setup text" readOnly onFocus={e => e.target.select()} rows={5} value={manual}/>}
    <p>For Codex, run the command in your Apsis folder, then restart Codex. Access applies to all local clients under your OS account.</p>
    <a href="https://github.com/uknijay/Apsis/blob/main/docs/terminal-mcp.md" target="_blank" rel="noreferrer">Setup and removal <ExternalLink size={13}/></a>
  </details>;
}
