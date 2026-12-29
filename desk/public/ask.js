// One small form in a dialog: ask({title, intro, fields, submit}) -> the answers, or null if it was closed.
// field: {key, label, type: text | date | number | select | check | choice, value, options: [[value, label]], hint, optional, min, max}
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
let n = 0;
export const asking = () => !!document.querySelector("dialog.ask[open]");
// save(values): saves and may throw; its message is shown in the form, which stays open with what was typed
export function ask({ title, intro, fields, submit = "Save", go = false, save }) {
  return new Promise((resolve) => {
    const from = document.activeElement?.dataset?.k, d = el("dialog", "ask"), form = el("form"), id = `ask-${++n}`, get = {};
    const h = el("h2", null, title); h.id = id; d.setAttribute("aria-labelledby", id);
    form.append(h); if (intro) form.append(el("p", "ask-intro", intro));
    for (const f of fields) {
      if (f.type === "choice") {                    // yes / no and the like: nothing is chosen for the person
        const set = el("fieldset", "ask-choice"); set.append(el("legend", null, f.label));
        for (const [v, label] of f.options) {
          const l = el("label"), i = el("input"); i.type = "radio"; i.name = `${id}-${f.key}`; i.value = String(v); i.required = true;
          l.append(i, el("span", null, label)); set.append(l);
        }
        get[f.key] = () => f.options.find(([v]) => String(v) === set.querySelector("input:checked")?.value)?.[0];
        form.append(set); continue;
      }
      const l = el("label", f.type === "check" ? "ask-check" : "ask-field"), i = el(f.type === "select" ? "select" : "input");
      if (f.type === "select") i.append(...f.options.map(([v, label]) => new Option(label, v)));
      else i.type = f.type === "check" ? "checkbox" : f.type;
      if (f.type === "check") { i.checked = !!f.value; l.append(i, el("span", null, f.label)); }
      else { i.value = f.value ?? ""; l.append(el("span", null, f.label), i); }
      if (f.type === "text") { i.maxLength = f.max || 200; i.autocomplete = "off"; }
      else if (f.type !== "check") { if (f.min != null) i.min = f.min; if (f.max != null) i.max = f.max; }
      if (f.placeholder) i.placeholder = f.placeholder;
      i.required = f.type !== "check" && !f.optional;
      if (f.hint) l.append(el("small", null, f.hint));
      if (f.onchange) i.onchange = () => f.onchange(i, form);
      l.dataset.key = f.key;
      get[f.key] = () => (f.type === "check" ? i.checked : f.type === "number" ? (i.value === "" ? null : +i.value) : i.value.trim());
      form.append(l);
    }
    const msg = el("p", "ask-msg"); msg.setAttribute("role", "alert");
    const acts = el("div", "ask-acts"), ok = el("button", `btn ${go ? "btn-done" : "btn-primary"}`, submit), no = el("button", "btn btn-quiet", "Cancel");
    ok.type = "submit"; no.type = "button"; no.onclick = () => d.close();
    acts.append(ok, no); form.append(msg, acts); d.append(form); document.body.append(d);
    let out = null;
    form.onsubmit = async (e) => {
      e.preventDefault();
      const values = Object.fromEntries(Object.entries(get).map(([k, f]) => [k, f()]));
      ok.disabled = true; msg.textContent = "";
      try { if (save) await save(values); out = values; d.close(); } catch (err) { msg.textContent = err.message; ok.disabled = false; }
    };
    d.onclick = (e) => { if (e.target === d) d.close(); };
    // the page may have been drawn again underneath: back to the same button, or one like it
    const refocus = () => { if (from && document.activeElement === document.body) (document.querySelector(`[data-k="${CSS.escape(from)}"]`) || document.querySelector(`[data-k^="${from.split("|")[0]}|"]`))?.focus({ preventScroll: true }); };
    d.onclose = () => { d.remove(); resolve(out); setTimeout(refocus); };
    d.showModal();
  });
}
