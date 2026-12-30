// The notes window: the list of projects, and the notes page beside it.
import { html, render, useCallback, useEffect, useRef, useState } from "/preact-htm.js";
import { Icon, cx, enter, plural } from "/lib.js";
import { Ask, Gone, Theme, Toasts, keep, saved, useTheme, useToasts } from "/frame.js";
import { Notes, useNotes } from "/notes.js";

const COMMAND = "second-brain open";
const place = () => decodeURIComponent(location.hash.slice(1).split("/").slice(1).join("/"));

function App() {
  const [theme, setTheme] = useTheme(), [toasts, say, unsay] = useToasts(), [question, ask] = useState(null);
  const [rest, setRest] = useState(place()), [project, setProject] = useState(saved("notes-project", "")), heading = useRef();
  useEffect(() => { const go = () => setRest(place()); addEventListener("hashchange", go); return () => removeEventListener("hashchange", go); }, []);
  const notes = useNotes(project, say), { data, lost } = notes;
  const choose = useCallback((id) => { keep("notes-project", id); setProject(id); }, []);
  if (lost && !data) return html`<${Gone} why=${lost} command=${COMMAND} />`;
  const all = data ? data.projects.reduce((n, p) => n + p.notes, 0) : 0;
  return html`<div class="app">
    <a class="skip" href="#main" onClick=${(e) => { e.preventDefault(); heading.current?.focus(); }}>Skip to the page</a>
    <aside class="side" aria-label="Titrate Second Brain">
      <a class="brand" href="#notes"><img src="/logo.svg" width="30" height="30" alt="" /><span>Second Brain</span></a>
      ${data && html`<div class="projects"><h2>Projects</h2><ul class="scroll">
        <li><button aria-pressed=${!data.project} onClick=${() => choose("")}><span>All notes</span><small aria-label=${plural(all, "note")}>${all}</small></button></li>
        ${data.projects.map((p) => html`<li key=${p.id}><button aria-pressed=${p.id === data.project} title=${p.id} onClick=${() => choose(p.id)}><span>${p.name}</span><small aria-label=${plural(p.notes, "note")}>${p.notes}</small></button></li>`)}</ul></div>`}
      <div class="foot">${data?.forgotten > 0 && html`<a class="theme forgotten" href="#notes/forgotten" aria-label=${`Forgotten notes (${data.forgotten})`}><${Icon} name="trash" size="18" /><span>Forgotten (${data.forgotten})</span></a>`}
        <${Theme} theme=${theme} set=${setTheme} /></div>
    </aside>
    <main class="sheet" id="main">
      ${lost && html`<p class="lost" role="alert"><${Icon} name="warn" /><span>${lost === "stopped" ? html`This page has stopped, so it can no longer save. Copy what you have not saved, then start it again with <code>${COMMAND}</code>.`
        : lost === "locked" ? "The program was started again, so this window can no longer save. Copy what you have not saved, then use the new window." : lost}</span></p>`}
      <${Notes} base="notes" notes=${notes} rest=${rest} say=${say} ask=${ask} heading=${heading} projects=${data && html`<label class=${cx("only-narrow", "choose")}><span class="sr">Project</span>
        <select value=${data.project} onChange=${(e) => choose(e.target.value)}><option value="">All notes</option>${data.projects.map((p) => html`<option key=${p.id} value=${p.id}>${p.name}</option>`)}</select></label>`} />
    </main>
    ${question && html`<${Ask} question=${question} close=${() => ask(null)} />`}
    <${Toasts} items=${toasts} drop=${unsay} />
  </div>`;
}

enter().then((ok) => render(ok ? html`<${App} />` : html`<${Gone} why="locked" command=${COMMAND} />`, document.getElementById("app")));
