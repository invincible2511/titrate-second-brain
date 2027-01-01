// Shared pieces: talking to the server, words and times, and the small parts every page uses.
import { html, useCallback, useEffect, useLayoutEffect, useRef, useState } from "/preact-htm.js";

let token = "";
const KEY = "page-token";

export class Problem extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

// The address holds a code that works once. It is swapped for the token, which stays in this tab.
export async function enter(home = "") {
  const code = new URLSearchParams(location.hash.slice(1)).get("enter");
  if (code) {
    history.replaceState(null, "", `/${home}`);
    try { sessionStorage.setItem(KEY, (await call("/page/enter", { code })).token); } catch { /* an old link: the token may still be here */ }
  }
  token = sessionStorage.getItem(KEY) || "";
  return token !== "";
}

async function call(path, body) {
  const headers = { "X-Page-Token": token }, sent = body && new Blob([JSON.stringify(body)]);
  if (sent?.size > 500_000) throw new Problem("That is too long to save here.", 413);   // the server would drop the connection
  let answer;
  try {
    answer = await fetch(path, body === undefined ? { headers }
      : { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: sent });
  } catch { throw new Problem("The program behind this page has stopped.", 0); }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw new Problem(data.error || "That did not work.", answer.status);
  return data;
}
export const get = (path, query = {}) => call(`${path}?${new URLSearchParams(query)}`);
export const post = (path, body) => call(path, body);

export const cx = (...names) => names.filter(Boolean).join(" ");
export const number = (n) => n.toLocaleString("en-GB");
export const plural = (n, one, many = one + "s") => `${number(n)} ${n === 1 ? one : many}`;
export const words = (n) => ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"][n] || number(n);
export const list = (items, most = 3) => {
  const shown = items.slice(0, most), rest = items.length - shown.length;
  if (rest > 0) shown.push(`${rest} more`);
  return shown.length < 2 ? shown.join("") : `${shown.slice(0, -1).join(", ")} and ${shown.at(-1)}`;
};
export const clock = (at) => new Date(at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
export const day = (at) => {
  const that = new Date(at * 1000), back = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(that).setHours(0, 0, 0, 0)) / 864e5);
  return back <= 0 ? "Today" : back === 1 ? "Yesterday" : that.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
};
export const ago = (seconds) => seconds < 60 ? "just now" : seconds < 3600 ? `${plural(Math.floor(seconds / 60), "minute")} ago`
  : seconds < 86400 ? `${plural(Math.floor(seconds / 3600), "hour")} ago` : `${plural(Math.floor(seconds / 86400), "day")} ago`;
const PATHS = {
  notes: "M6 3.5h12v17H6zM9.5 8h5M9.5 12h5M9.5 16h3",
  edit: "M4 20l1-4L16.5 4.5l3 3L8 19zM14 7l3 3",
  trash: "M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10.5 11v5M13.5 11v5",
  past: "M4 12a8 8 0 1 0 2.6-5.9L4 8.5M4 4v4.5h4.5M12 8v4.5l3 2",
  bench: "M4 4h11v8H8.5L4 15.5zM18 9h2v11.5L15.5 17H9v-2",
  log: "M4 6h2M4 12h2M4 18h2M10 6h10M10 12h10M10 18h7",
  skills: "M12 7C10 5.4 7 4.9 3.5 5.2v13c3.5-.3 6.5.2 8.5 1.8 2-1.6 5-2.1 8.5-1.8v-13C17 4.9 14 5.4 12 7ZM12 7v13",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM16 16l4.5 4.5",
  light: "M12 16.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9ZM12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  dark: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z",
  auto: "M3 5h18v11H3zM8.5 20h7M12 16v4",
  file: "M6 3h8l4 4v14H6zM14 3v4h4",
  folder: "M3 6h6l2 2.5h10V19H3z",
  warn: "M12 4 2.8 19.5h18.4zM12 10v4.5M12 17v.2",
  check: "M5 12.5l4.5 4.5L19 7.5",
  close: "M6 6l12 12M18 6 6 18",
  copy: "M9 9h11v11H9zM15 9V4H4v11h5",
  save: "M12 4v11M7.5 10.5 12 15l4.5-4.5M4 19.5h16",
  plus: "M12 5v14M5 12h14",
  pause: "M8.5 5.5v13M15.5 5.5v13",
  play: "M8 5.5v13l10.5-6.5z",
  stop: "M7 7h10v10H7z",
  back: "M14.5 6l-6 6 6 6",
};
// More pictures, for the pages of another program.
export const draw = (more) => Object.assign(PATHS, more);
export const Icon = ({ name, size = 20 }) => html`<svg class="icon" viewBox="0 0 24 24" width=${size} height=${size} fill="none" stroke="currentColor"
  stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d=${PATHS[name]} /></svg>`;

export function Dialog({ label, close, children, wide }) {
  const box = useRef();
  useLayoutEffect(() => {   // at once, so that it gets what is typed right after it opens
    const before = document.activeElement;
    const it = box.current;
    it.showModal();
    // closed first, because nothing outside an open dialog can take the focus
    return () => { it.close(); (before?.isConnected && before !== document.body ? before : document.querySelector("h1"))?.focus({ preventScroll: true }); };
  }, []);
  return html`<dialog ref=${box} aria-label=${label} class=${cx("dialog", wide && "wide")} onCancel=${(e) => { e.preventDefault(); close(); }}
    onMouseDown=${(e) => { if (e.target === box.current) close(); }}><div class="dialog-body">${children}</div></dialog>`;
}

// A button that waits for its work and cannot be pressed twice.
export function Action({ run, children, ...more }) {
  const [busy, setBusy] = useState(false), alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  const press = async () => {
    if (busy) return;
    setBusy(true);
    try { await run(); } finally { if (alive.current) setBusy(false); }
  };
  return html`<button type="button" ...${more} aria-busy=${busy} onClick=${press}>${children}</button>`;
}

// Something the server keeps. Only the newest answer counts, and nothing is asked again until the last change is saved.
export function useKept(path, query, say) {
  const [data, set] = useState(null), [bad, setBad] = useState(""), now = useRef({ asked: 0, saving: 0 }).current;
  now.query = query; now.has = data !== null;
  const load = useCallback(async () => {
    const mine = ++now.asked;
    try { const answer = await get(path, now.query); if (mine === now.asked) { set(answer); setBad(""); } }
    catch (e) { if (mine === now.asked) { if (!now.has) setBad(e.message); else if (e.status) say(e.message, "bad"); } }
  }, [path, say]);
  const during = useCallback(async (work) => {
    now.asked++; now.saving++;
    try { return await work(); } finally { if (!--now.saving) await load(); }
  }, [load]);
  return { data, set, bad, load, during };
}

export const Failed = ({ why, again }) => html`<div class="start"><h2>This could not be loaded</h2><p>${why}</p><${Action} class="btn" run=${again}>Try again<//></div>`;

export function useLater(value, wait) {
  const [now, setNow] = useState(value);
  useEffect(() => { const t = setTimeout(() => setNow(value), wait); return () => clearTimeout(t); }, [value, wait]);
  return now;
}

export const copy = (text, say, name = "") => navigator.clipboard.writeText(text).then(() => say("Copied"),
  () => say(name ? `Copying ${name} was blocked. Select it and press Ctrl+C.` : `Copying was blocked: ${text}`, "bad"));
