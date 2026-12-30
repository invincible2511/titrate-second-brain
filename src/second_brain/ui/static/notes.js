// The notes page: the list with its search, one note to read or change, and the forgotten ones.
import { html, useCallback, useEffect, useRef, useState } from "/preact-htm.js";
import { Action, Icon, ago, copy, cx, get, plural, post, useLater } from "/lib.js";
import { Markdown } from "/markdown.js";

const POLL = 15000, POLL_HIDDEN = 45000;
// What is typed and not saved yet, so that opening another note loses nothing.
const drafts = new Map();
addEventListener("beforeunload", (e) => { if (drafts.size) e.preventDefault(); });
const when = (iso) => ago(Math.max(0, (Date.now() - new Date(iso)) / 1000));
const at = (version) => new Date(version.replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)-(\d{3})\d*$/, "$1-$2-$3T$4:$5:$6.$7Z"));

// The list, asked again now and then: AI tools add notes while the page is open.
export function useNotes(project, say) {
  const [data, set] = useState(null), [lost, setLost] = useState(""), [text, setText] = useState(""), [pages, setPages] = useState(1);
  const words = useLater(text, 200), asked = useRef(0);
  const load = useCallback(async () => {
    const mine = ++asked.current;
    try {
      let all = null;
      for (let page = 0; page < pages && (!all || all.more); page += 1) {
        const next = await get("/api/notes", { project, q: words, from: all ? all.items.length : 0 });
        all = all ? { ...next, items: [...all.items, ...next.items] } : next;
      }
      if (mine === asked.current) { set(all); setLost(""); }
    } catch (e) { if (mine === asked.current) setLost(e.status === 401 ? "locked" : e.status === 0 ? "stopped" : e.message); }
  }, [project, words, pages]);
  useEffect(() => setPages(1), [project, words]);
  useEffect(() => {
    let timer, on = true;
    const next = async () => { clearTimeout(timer); await load(); if (on) timer = setTimeout(next, document.hidden ? POLL_HIDDEN : POLL); };
    const seen = () => { if (!document.hidden) next(); };
    next();
    document.addEventListener("visibilitychange", seen);
    return () => { on = false; clearTimeout(timer); document.removeEventListener("visibilitychange", seen); };
  }, [load]);
  const attempt = useCallback(async (work) => { try { return await work(); } catch (e) { say(e.message, "bad"); return null; } }, [say]);
  return { data, lost, text, setText, load, attempt, more: () => setPages((n) => n + 1) };
}

const day = (text) => /^\d{4}-\d\d-\d\d/.test(text || "") ? new Date(`${text.slice(0, 10)}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : text;
let told = false;   // a full disk stays full: once is enough
const warned = (answer, say) => (answer.warnings || []).forEach((w) => {
  const free = /^low disk space: (\S+ \S+) free/.exec(w)?.[1];
  if (!free) say(w, "bad"); else if (!told) { told = true; say(`Your disk is nearly full: ${free} free`, "bad"); }
});
// The words that were found come in [brackets].
const hit = (text) => text.replace(/(^|\s)#+\s/g, "$1").replaceAll("`", "").split(/(\[[^[\]]+\])/).map((part) => /^\[.+\]$/.test(part) ? html`<mark>${part.slice(1, -1)}</mark>` : part);

function Fields({ draft, set, save, children, fresh }) {
  const keys = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); } };
  return html`<form class="editor" onSubmit=${(e) => e.preventDefault()} onKeyDown=${keys}>
    <div class="field"><label for="n-title">Title</label><input id="n-title" type="text" maxlength="200" autocomplete="off" value=${draft.title} onInput=${(e) => set({ ...draft, title: e.target.value })} /></div>
    <div class="field"><label for="n-body">Note</label><textarea id="n-body" class="long" autofocus=${!fresh} value=${draft.body} onInput=${(e) => set({ ...draft, body: e.target.value })} aria-describedby="n-tip"></textarea>
      <small id="n-tip">Markdown works. Write [[title of another note]] to link to it.</small></div>${children}</form>`;
}

function New({ base, notes, say, mark }) {
  const EMPTY = { title: "", body: "", project: notes.data.project || "global" };
  const [draft, show] = useState(drafts.get("") || EMPTY), title = useRef();
  const set = (d) => { if (d.title || d.body) drafts.set("", d); else drafts.delete(""); show(d); mark(); };
  useEffect(() => title.current?.focus({ preventScroll: true }), []);
  const places = notes.data.projects.filter((p) => !p.id.startsWith("team:"));
  if (!places.some((p) => p.id === "global")) places.unshift({ id: "global", name: "Every project" });
  const ready = draft.title.trim() && draft.body.trim();
  const save = async () => {
    if (!ready) return;
    const made = await notes.attempt(() => post("/api/note/add", draft));
    if (!made) return;
    drafts.delete(""); warned(made, say); say("Saved"); await notes.load(); location.hash = `${base}/${encodeURIComponent(made.id)}`;
  };
  return html`<article class="reader"><header><a class="btn small quiet only-narrow" href=${`#${base}`}><${Icon} name="back" size="18" />Back</a><h2 ref=${title} tabindex="-1">New note</h2></header>
    <${Fields} draft=${draft} set=${set} save=${save} fresh>
      <div class="field"><label for="n-project">Where it is used</label><select id="n-project" value=${draft.project} onChange=${(e) => set({ ...draft, project: e.target.value })}>${places.map((p) => html`<option key=${p.id} value=${p.id}>${p.name}</option>`)}</select></div>
      <div class="acts stick"><${Action} class="btn main" disabled=${!ready} run=${save}>Save note<//><a class="btn quiet" href=${`#${base}`} onClick=${() => { drafts.delete(""); mark(); }}>Cancel</a></div><//></article>`;
}

function Links({ base, title, items }) {
  return items?.length > 0 && html`<section class="links"><h3>${title}</h3><p>${items.map((n) => html`<a key=${n.id} class="chip" href=${`#${base}/${encodeURIComponent(n.id)}`}>${n.title}</a>`)}</p></section>`;
}

function Past({ note, notes, say, opened }) {
  const [old, show] = useState(null);
  const look = (version) => notes.attempt(async () => show({ version, ...await get("/api/note", { id: note.id, version }) }));
  const back = async () => {
    const done = await notes.attempt(() => post("/api/note/restore", { id: note.id, seen: note.seen, version: old.version }));
    if (done) { warned(done, say); say("That version is back"); await opened(); await notes.load(); }
  };
  return html`<details class="past"><summary>${plural(note.versions.length, "earlier version")}</summary>
    <ul>${note.versions.map((v) => html`<li key=${v}><button class="btn small quiet" aria-pressed=${old?.version === v} onClick=${() => look(v)}><${Icon} name="past" size="16" />Until ${at(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</button></li>`)}</ul>
    ${old && html`<div class="old"><h3>${old.title}</h3><pre class="scroll" tabindex="0">${old.body}</pre>${!note.fixed && html`<${Action} class="btn small" run=${back}>Bring this version back<//>`}</div>`}</details>`;
}

function Reader({ id, base, notes, say, ask, mark }) {
  const [note, set] = useState(null), [bad, setBad] = useState(""), [draft, show] = useState(drafts.get(id) || null), [newer, setNewer] = useState(false), title = useRef();
  const open = useCallback(async () => { const now = await get("/api/note", { id }); set(now); setBad(""); setNewer(false); return now; }, [id]);
  useEffect(() => { let on = true; open().catch((e) => on && setBad(e.message)); return () => { on = false; }; }, [open]);
  useEffect(() => { if (!draft) title.current?.focus({ preventScroll: true }); }, [!note, !draft]);
  // Someone else may change the note while it is read here. While it is being written, saving finds out.
  const stamp = notes.data?.items.find((n) => n.id === id)?.modified;
  useEffect(() => { if (note && !draft) open().catch(() => {}); }, [stamp]);
  if (bad) return html`<p class="hint">${bad}</p>`;
  if (!note) return html`<div class="wait" aria-busy="true"><i></i><i></i></div>`;
  const write = (d) => { if (d && (d.title !== d.was.title || d.body !== d.was.body)) drafts.set(id, d); else drafts.delete(id); show(d); mark(); };
  const start = () => write({ title: note.title, body: note.body, seen: note.seen, was: { title: note.title, body: note.body } });
  const dirty = drafts.has(id);
  const save = async () => {
    if (!dirty || !draft.title.trim()) return;
    const work = () => post("/api/note/edit", { id, seen: draft.seen, title: draft.title, body: draft.body }).catch((e) => { if (e.status !== 409) throw e; setNewer(true); });
    const done = await notes.attempt(work);
    if (!done) return;
    write(null); warned(done, say);
    const now = await open(), [last] = now.versions;
    const undo = last && { name: "Undo", run: () => notes.attempt(async () => { await post("/api/note/restore", { id, seen: done.seen, version: last }); say("Your change is undone"); await open(); await notes.load(); }) };
    say(done.unlinked.length ? `Saved. ${plural(done.unlinked.length, "note")} linked to the old title and no longer ${done.unlinked.length === 1 ? "leads" : "lead"} here: ${done.unlinked.map((n) => n.title).join(", ")}` : "Saved", "", undo);
    await notes.load();
  };
  const forget = () => ask({ title: `Forget “${note.title}”?`, yes: "Forget it", text: "It moves to the trash folder beside your notes, and your AI tools no longer find it. You can bring it back at any time.", run: async () => {
    const done = await notes.attempt(() => post("/api/note/forget", { id }));
    if (!done) return;
    drafts.delete(id); location.hash = base; warned(done, say);
    say(done.replaced ? "Forgotten. The older note it replaced is found again" : "Forgotten", "", { name: "Undo", run: () => notes.attempt(async () => { await post("/api/note/put_back", { id }); say("It is back"); await notes.load(); location.hash = `${base}/${encodeURIComponent(id)}`; }) });
    await notes.load();
  } });
  const head = html`<header><a class="btn small quiet only-narrow" href=${`#${base}`}><${Icon} name="back" size="18" />Back</a><h2 ref=${title} tabindex="-1">${draft ? "Change note" : note.title}</h2>
    ${!draft && html`<p>${[note.project, note.type, day(note.date)].filter(Boolean).join(", ")}</p>
      <div class="acts">${!note.fixed && html`<button class="btn small main" onClick=${start}><${Icon} name="edit" size="16" />Edit</button><button class="btn small" onClick=${forget}><${Icon} name="trash" size="16" />Forget</button>`}
        <button class="btn small quiet" onClick=${() => copy(note.path, say)}><${Icon} name="copy" size="16" />Copy the file’s path</button></div>
      ${note.fixed && html`<p class="fixed">Read only here: ${note.fixed}.</p>`}`}</header>`;
  if (draft) return html`<article class="reader">${head}<${Fields} draft=${draft} set=${write} save=${save}><div class="stick">
    ${newer && html`<div class="note bad" role="alert"><${Icon} name="warn" /><span>This note was changed by another program since you opened it. Your text is still here.</span><button type="button" class="btn small" onClick=${() => copy(draft.body, say, "your text")}>Copy my text</button>
      <${Action} class="btn small" run=${() => notes.attempt(async () => { await open(); write(null); })}>Show the newer version<//></div>`}
    <div class="acts"><${Action} class="btn main" disabled=${!dirty || !draft.title.trim()} run=${save}>Save<//><button type="button" class="btn quiet" onClick=${() => write(null)}>${dirty ? "Discard changes" : "Cancel"}</button>
      <span class="soft">${dirty ? "Not saved yet" : ""}</span></div></div><//></article>`;
  const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
  const to = (link) => {
    const plain = link.split("#")[0], names = [link, plain, plain.split("/").at(-1)].map((n) => n.replace(/\.md$/i, ""));
    const n = (note.links || []).find((l) => names.some((name) => same(l.title, name) || same(l.id.split("/").at(-1).replace(/\.md$/, ""), name)));
    return n && `#${base}/${encodeURIComponent(n.id)}`;
  };
  return html`<article class="reader">${head}<div class="prose"><${Markdown} text=${note.body} to=${to} /></div>
    <${Links} base=${base} title="Links to" items=${note.links} /><${Links} base=${base} title="Linked from" items=${note.linked_from} />
    ${note.versions.length > 0 && html`<${Past} key=${note.seen} note=${note} notes=${notes} say=${say} opened=${open} />`}</article>`;
}

function Forgotten({ base, notes, say }) {
  const [items, set] = useState(null), title = useRef();
  const load = () => notes.attempt(async () => set((await get("/api/forgotten")).notes));
  useEffect(() => { load(); title.current?.focus({ preventScroll: true }); }, []);
  const back = (n) => notes.attempt(async () => { warned(await post("/api/note/put_back", { id: n.id }), say); say(`“${n.title}” is back`); await notes.load(); await load(); });
  return html`<article class="reader"><header><a class="btn small quiet only-narrow" href=${`#${base}`}><${Icon} name="back" size="18" />Back</a><h2 ref=${title} tabindex="-1">Forgotten notes</h2><p>They are in the trash folder beside your notes. Nothing empties it by itself.</p></header>
    <ul class="gone-list">${(items || []).map((n) => html`<li key=${n.id + n.at}><span><b>${n.title}</b><small>${when(n.at)}</small></span><${Action} class="btn small" run=${() => back(n)}>Bring back<//></li>`)}
      ${items && !items.length && html`<li class="hint">Nothing is forgotten.</li>`}</ul></article>`;
}

export function Notes({ base, notes, rest, say, ask, heading, projects }) {
  const { data, text, setText } = notes, find = useRef(), box = useRef(), [, mark] = useState(0), was = useRef("");
  useEffect(() => {
    const key = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); find.current?.focus(); find.current?.select(); } };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  // Going back on a narrow screen returns to the note's place in the list.
  useEffect(() => { if (was.current && !rest) box.current?.querySelector(`[href="#${base}/${CSS.escape(encodeURIComponent(was.current))}"]`)?.focus(); was.current = rest; }, [rest]);
  const count = data ? data.projects.reduce((n, p) => n + (!data.project || p.id === data.project ? p.notes : 0), 0) : 0;
  const shared = { base, notes, say, ask, mark: () => mark((n) => n + 1) };
  const unsaved = (id) => drafts.has(id) && html` <small class="bad">Not saved yet</small>`;
  return html`<header class="bar"><div><h1 ref=${heading} tabindex="-1">Notes</h1><p>${data ? `${plural(count, "note")} that your AI tools can find` : "Loading"}</p>${projects}</div>
      <a class="btn main" href=${`#${base}/new`}><${Icon} name="plus" size="18" />New note${rest !== "new" && unsaved("")}</a></header>
    ${!data ? html`<div class="wait" aria-busy="true"><i></i><i></i><i></i></div>` : html`<div class=${cx("duo own notes", rest && "picked")} ref=${box}>
      <section class="pane column" aria-label="Your notes"><label class="search"><${Icon} name="search" size="18" /><span class="sr">Search notes</span><input ref=${find} type="search" placeholder="Search notes" value=${text} onInput=${(e) => setText(e.target.value)} /><kbd>Ctrl K</kbd></label>
        <ul class="cards scroll">${data.items.map((n) => html`<li key=${n.id}><a href=${`#${base}/${encodeURIComponent(n.id)}`} aria-current=${rest === n.id ? "true" : undefined}><b>${n.title}</b>${unsaved(n.id)}
            <span>${n.snippet ? hit(n.snippet) : [!data.project && n.project, when(n.modified)].filter(Boolean).join(", ")}</span></a></li>`)}
          ${data.more && html`<li class="tip"><button class="btn small" onClick=${notes.more}>Show more</button></li>`}
          ${!data.items.length && html`<li class="hint" role="status">${text ? "No note has these words." : "No notes here yet."}</li>`}</ul></section>
      <div class="scroll pane">${rest === "new" ? html`<${New} ...${shared} />` : rest === "forgotten" ? html`<${Forgotten} ...${shared} />` : rest ? html`<${Reader} key=${rest} id=${rest} ...${shared} />`
        : html`<div class="start"><h2>${count ? "Choose a note to read or change" : "Save your first note"}</h2><p>${count ? "What you change here is what your AI tools find next." : "Write down a decision or a preference once. Your AI tools find it again when it fits what you ask."}</p>${!count && html`<a class="btn main" href=${`#${base}/new`}>New note</a>`}</div>`}</div></div>`}`;
}
