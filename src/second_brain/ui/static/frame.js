// What every page has around it: colours, messages, questions, and what it says when it cannot be used.
import { html, useCallback, useEffect, useRef, useState } from "/preact-htm.js";
import { Action, Dialog, Icon, cx } from "/lib.js";

export const THEMES = { auto: ["light", "Colours follow your system"], light: ["dark", "Light colours"], dark: ["auto", "Dark colours"] };
export const saved = (key, other) => { try { return localStorage.getItem(key) || other; } catch { return other; } };
export const keep = (key, value) => { try { localStorage.setItem(key, value); } catch { /* private window: it lasts until the page closes */ } };

export function useTheme() {
  const [theme, set] = useState(saved("page-theme", "auto"));
  useEffect(() => {
    if (theme === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = theme;
    keep("page-theme", theme);
  }, [theme]);
  return [theme, set];
}

export function useToasts() {
  const [items, set] = useState([]), n = useRef(0);
  const say = useCallback((text, kind = "", act = null) => {
    if (!text) return;
    const id = ++n.current;
    set((all) => { const rest = all.filter((t) => t.text !== text && !(act && t.act));   // only the last thing done can be undone
      return [...rest.filter((t) => t.kind === "bad").slice(-3), { id, text, kind, act }]; });
    if (kind !== "bad") setTimeout(() => set((all) => all.filter((t) => t.id !== id)), act ? 12000 : 5000);   // what went wrong stays until it is read
  }, []);
  return [items, say, (id) => set((all) => all.filter((t) => t.id !== id))];
}

export function Ask({ question, close }) {
  return html`<${Dialog} label=${question.title} close=${close}>
    <h2>${question.title}</h2><p>${question.text}</p>
    <div class="acts end"><button class="btn quiet" onClick=${close}>Cancel</button>
      <${Action} class="btn need" autofocus run=${async () => { await question.run(); close(); }}>${question.yes}<//></div><//>`;
}

export function Gone({ why, command }) {
  return html`<div class="gone"><img src="/logo.svg" width="56" height="56" alt="" />
    <h1>${why === "locked" ? "Open this page from a terminal" : "This page has stopped"}</h1>
    <p>${why === "locked" ? "For your safety, it only works in the window that its program opened." : "It stops by itself after half an hour without a page open."} Start it with:</p>
    <code>${command}</code></div>`;
}

export const Theme = ({ theme, set }) => html`<button class="theme" title=${THEMES[theme][1]} aria-label=${`${THEMES[theme][1]}. Change`} onClick=${() => set(THEMES[theme][0])}>
  <${Icon} name=${theme} size="18" /><span>${THEMES[theme][1]}</span></button>`;

export const Toasts = ({ items, drop }) => html`<div class="toasts" role="status" aria-live="polite">${items.map((t) => html`<div key=${t.id} class=${cx("toast", t.kind)}>
  <${Icon} name=${t.kind === "bad" ? "warn" : "check"} size="18" /><span>${t.text}</span>
  ${t.act && html`<button class="undo" onClick=${() => { drop(t.id); t.act.run(); }}>${t.act.name}</button>`}<button aria-label="Dismiss" onClick=${() => drop(t.id)}><${Icon} name="close" size="16" /></button></div>`)}</div>`;
