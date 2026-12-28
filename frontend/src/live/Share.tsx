import { useMemo, useState } from "react";
import { Check, Copy, Share2 } from "lucide-react";
import qrcode from "qrcode-generator";

/** A link made here would point every friend's phone at itself. */
const ONLY_HERE = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
export const linkTo = (kind: "trip" | "join", code: string) => `${location.origin}${location.pathname}#${kind}=${code}`;

export function ShareButton({ url, text, children, main }: { url: string; text: string; children: string; main?: boolean }) {
  const [state, setState] = useState<"" | "copied" | "show">("");
  return <div className="invite">
    <button type="button" className={main ? "ua-btn-start" : "ua-btn-details"} onClick={async () => {
      if (navigator.share) { try { await navigator.share({ title: "Unison", text, url }); return; } catch (e) { if ((e as Error).name === "AbortError") return; } }
      try { await navigator.clipboard.writeText(url); setState("copied"); setTimeout(() => setState(""), 2500); } catch { setState("show"); }
    }}>{state === "copied" ? <Check size={17} /> : "share" in navigator ? <Share2 size={17} /> : <Copy size={17} />}{state === "copied" ? "Link copied" : children}</button>
    {state === "show" && <input readOnly aria-label="Link to copy" value={url} onFocus={e => e.target.select()} autoFocus />}
  </div>;
}

function Code({ url }: { url: string }) {
  const { size, path } = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(url);
    qr.make();
    const size = qr.getModuleCount();
    let path = "";
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (qr.isDark(y, x)) path += `M${x} ${y}h1v1h-1z`;
    return { size, path };
  }, [url]);
  // Always dark on white with a clear border, in dark mode too, or cameras cannot read it.
  return <svg className="qr" viewBox={`-4 -4 ${size + 8} ${size + 8}`} role="img" aria-label="QR code of the invitation"><rect x={-4} y={-4} width={size + 8} height={size + 8} fill="#fff" /><path d={path} fill="#1b1424" shapeRendering="crispEdges" /></svg>;
}

/** One invitation for the whole group: scan it across the table, or drop it in the group chat. */
export function InviteCard({ code, what }: { code: string; what: string }) {
  const url = linkTo("join", code);
  return <section className="invite-card">
    <Code url={url} />
    <div><h2>Bring your friends</h2><p>They scan this or open the link, and add their own station.</p>
      <ShareButton main url={url} text={`${what}. Add your station and we’ll find the way to go together:`}>Send the link</ShareButton></div>
    {ONLY_HERE && <p className="problem">This link only opens on this computer. To invite phones, open Unison at its network address instead.</p>}
  </section>;
}
