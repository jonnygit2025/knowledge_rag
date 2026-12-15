// Note editor for the weekly report preview (app page Design > PDF).
// Adapted from dwh-docs/documentazioni/flussi_dataload/editor (editor.mjs, model.mjs):
// Shadow DOM interface, "Seleziona elemento" mode, Alt for the container, panel with the
// element id, current text and note, list of notes, "Copia istruzioni" with a selectable
// fallback, JSON export. Here the id is the element's data-ui-key (or the nearest
// ancestor's), shown with its data-ui-label; notes live in memory (the preview is a data:
// iframe with an opaque origin, where localStorage usually throws) and travel as JSON
// files. REPORT_WEEK is defined just before this file by report_editor.py.
(() => {
  'use strict';
  const week = typeof REPORT_WEEK === 'string' ? REPORT_WEEK : '';
  const MODEL_FILES = 'src/knowledge_rag/report.py (render_report_html) e src/knowledge_rag/report_assets/report.css';
  const STORE = 'report-notes:v1:' + week;
  const EXCERPT = 200;

  // ------------------------------------------------------------------ model
  const clean = text => String(text || '').replace(/\s+/g, ' ').trim();
  const keyOf = element => element?.getAttribute?.('data-ui-key') || '';
  const labelOf = element => element?.getAttribute?.('data-ui-label') || '';
  // Element to annotate: the clicked node, or its nearest ancestor with a data-ui-key.
  const keyed = node => (node instanceof Element ? node.closest('[data-ui-key]') : null);
  const parentKeyed = element => keyed(element?.parentElement);
  const byKey = key => Array.from(document.querySelectorAll('[data-ui-key]')).find(e => keyOf(e) === key) || null;
  // Text as written in the source (no CSS text-transform, unlike innerText), with a space
  // between blocks and labels that textContent would glue together; none around inline
  // formatting, so "**bold**," stays "bold,".
  const INLINE = /^(a|b|i|em|strong|code|sup|sub|small)$/;
  function readable(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    let text = '', previous = null;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const glue = previous && (INLINE.test(previous.parentElement.localName) || INLINE.test(node.parentElement.localName));
      text += (previous && !glue ? ' ' : '') + node.data;
      previous = node;
    }
    return text;
  }
  function currentText(element) {
    const text = clean(readable(element));
    return text.length > EXCERPT ? text.slice(0, EXCERPT) + '…' : text;
  }
  function validNotes(value) {
    const list = Array.isArray(value) ? value : Array.isArray(value?.notes) ? value.notes : [];
    return list
      .filter(n => n && typeof n.key === 'string' && n.key && typeof n.comment === 'string')
      .map(n => ({
        key: n.key,
        label: typeof n.label === 'string' ? n.label : '',
        currentText: typeof n.currentText === 'string' ? n.currentText : '',
        proposedText: typeof n.proposedText === 'string' && n.proposedText.trim() ? n.proposedText : null,
        comment: n.comment,
        updatedAt: typeof n.updatedAt === 'string' ? n.updatedAt : '',
        // Week the note was written on, when it differs from the preview's (imported file).
        ...(typeof n.sourceWeek === 'string' && n.sourceWeek && n.sourceWeek !== week ? { sourceWeek: n.sourceWeek } : {}),
      }));
  }
  function instructions(notes) {
    return [
      'Modifiche richieste al report PDF',
      'Settimana: ' + week,
      'File del modello: ' + MODEL_FILES,
      '',
      ...notes.flatMap(note => [
        '### ' + note.key + (note.label ? ' · ' + note.label : ''),
        ...(note.sourceWeek ? ['Nota scritta sulla settimana: ' + note.sourceWeek] : []),
        'Testo attuale: ' + (note.currentText || '(nessun testo)'),
        ...(note.proposedText !== null ? ['Testo proposto: ' + note.proposedText] : []),
        'Richiesta: ' + (note.comment || '(solo testo proposto)'),
        '',
      ]),
    ].join('\n');
  }

  // -------------------------------------------------------------- interface
  const host = document.createElement('div');
  host.id = 'ui-editor-host';
  document.body.append(host);
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `
<style>
 :host{all:initial;font:13px/1.5 system-ui,sans-serif;color:#1c1917}*{box-sizing:border-box}[hidden]{display:none!important}
 button,input,textarea{font:inherit}button{cursor:pointer;border:1px solid #cbd5d5;border-radius:6px;background:#fff;color:#043946;padding:6px 10px;line-height:1.4}button:hover{background:#e5eced}button:disabled{opacity:.5;cursor:default}button:focus-visible,textarea:focus-visible{outline:3px solid #bc5a27;outline-offset:2px}button[aria-pressed=true],.primary{background:#043946;color:#fff;border-color:#043946}
 .bar{position:fixed;bottom:12px;left:12px;right:12px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 10px;border:1px solid #cbd5d5;background:#fff;box-shadow:0 4px 24px #04394626;border-radius:8px;z-index:2147483600}.bar strong{margin-right:4px}.help{font-size:12px;color:#57534e;flex:1;min-width:150px}
 .panel{position:fixed;right:12px;top:12px;bottom:96px;width:min(380px,calc(100vw - 24px));overflow:auto;background:#fff;border:1px solid #b7c8ca;border-radius:8px;box-shadow:0 8px 40px #04394633;padding:16px;z-index:2147483601}
 .head{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px}h2{font-size:16px;margin:0}p{margin:8px 0}label{display:block;font-weight:600;margin:12px 0 6px}textarea{display:block;width:100%;border:1px solid #a8babb;border-radius:6px;background:#fff;color:#1c1917;padding:8px;resize:vertical;min-height:80px}
 .key{font:600 13px ui-monospace,monospace;overflow-wrap:anywhere}.muted{font-size:12px;color:#57534e}.actions,.crumbs{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.crumbs{max-height:110px;overflow:auto}.crumbs button{padding:2px 7px;font-size:11px}
 .excerpt{background:#f7f6f2;border-left:3px solid #b7c8ca;padding:8px;max-height:110px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
 .note{border-top:1px solid #e5eced;padding:8px 0}.note p{overflow-wrap:anywhere;white-space:pre-wrap}.note-head{display:flex;align-items:flex-start;gap:6px}.note-open{flex:1;min-width:0;text-align:left;overflow-wrap:anywhere}.note-delete{flex:none;width:32px;padding:6px 0;color:#991b1b}.empty{padding:12px;background:#f7f6f2}
 .status{margin:0;color:#043946;font-size:12px}.danger{color:#922c1a}.export{white-space:pre-wrap;min-height:200px;font:12px ui-monospace,monospace}
 .target{position:fixed;left:0;top:0;pointer-events:none;background:#043946;color:#fff;padding:3px 7px;border-radius:4px;font:12px system-ui;max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;z-index:2147483602}
</style>
<div class="bar" role="region" aria-label="Note sul report">
 <strong>Note</strong><button id="mode" aria-pressed="false">Seleziona elemento</button><button id="notes">Note (0)</button>
 <span class="help" id="hint">Attiva «Seleziona elemento» e clicca una parte del report per scrivere una nota.</span>
 <button id="copy">Copia istruzioni</button><button id="export">Esporta note</button><button id="import">Importa note</button>
 <input type="file" id="import-file" accept="application/json,.json" hidden>
</div>
<div class="target" id="hover-label" hidden></div>
<aside class="panel" id="panel" aria-label="Nota sull'elemento" hidden>
 <div class="head"><h2 id="heading">Elemento selezionato</h2><button id="close" aria-label="Chiudi pannello">Chiudi</button></div>
 <p class="status" id="status" role="status" aria-live="polite"></p>
 <div id="selection" hidden>
  <p class="key" id="key"></p><p class="muted" id="label"></p>
  <div class="crumbs" id="ancestors" aria-label="Contenitori"></div>
  <details><summary>Elementi interni</summary><div class="crumbs" id="children"></div></details>
  <label>Testo attuale</label><div class="excerpt" id="excerpt"></div>
  <label for="comment">Nota (modifica richiesta)</label><textarea id="comment" maxlength="12000" placeholder="Es. titolo più piccolo, più spazio sopra, colore meno acceso…"></textarea>
  <label for="proposed">Testo proposto (facoltativo)</label><textarea id="proposed" maxlength="20000" placeholder="Solo se vuoi cambiare il testo"></textarea>
  <div class="actions"><button class="primary" id="save">Salva nota</button><button id="discard">Scarta modifiche</button><button id="remove" class="danger">Elimina nota</button></div>
 </div>
 <div id="list" hidden></div>
 <div id="fallback" hidden><label for="fallback-text" id="fallback-title">Istruzioni da incollare in chat</label><textarea class="export" id="fallback-text" readonly></textarea><p class="muted" id="fallback-help">Se la copia automatica è bloccata, seleziona e copia questo testo.</p></div>
 <p class="muted" id="storage-help"></p>
</aside>`;

  const $ = id => root.getElementById(id);
  let notes = [], selected = null, hovered = null, inspecting = false, dirty = false, stored = false;
  try {
    const raw = window.localStorage.getItem(STORE);
    notes = raw ? validNotes(JSON.parse(raw)) : [];
    stored = true;
  } catch { /* opaque origin: notes stay in memory */ }
  $('storage-help').textContent = stored
    ? 'Le note restano in questo browser. Per passarle a un agente usa Copia istruzioni; per conservarle usa Esporta note.'
    : 'Le note restano solo in questa anteprima: si perdono se ricarichi la pagina o cambi settimana. Esportale per conservarle.';

  function status(message) { $('status').textContent = message; }
  function count() { $('notes').textContent = 'Note (' + notes.length + ')'; $('copy').disabled = $('export').disabled = !notes.length; }
  function mark() {
    for (const element of document.querySelectorAll('[data-ui-noted]')) element.removeAttribute('data-ui-noted');
    for (const note of notes) byKey(note.key)?.setAttribute('data-ui-noted', '');
  }
  function persist() {
    count(); mark();
    if (!stored) return;
    try { window.localStorage.setItem(STORE, JSON.stringify(notes)); } catch { stored = false; }
  }
  function clearHover() { hovered?.removeAttribute('data-ui-hover'); hovered = null; $('hover-label').hidden = true; }
  function canLeave() {
    if (!dirty) return true;
    $('panel').hidden = false;
    status('Hai modifiche non salvate: salva la nota o scartala prima di cambiare elemento.');
    return false;
  }
  function mode(enabled) {
    if (!enabled && !canLeave()) return;
    inspecting = enabled;
    document.body.classList.toggle('ui-inspecting', enabled);
    $('mode').setAttribute('aria-pressed', String(enabled));
    $('mode').textContent = enabled ? 'Termina selezione' : 'Seleziona elemento';
    $('hint').textContent = enabled
      ? 'Clicca una parte del report. Alt+clic: il contenitore. Esc: termina.'
      : 'Attiva «Seleziona elemento» e clicca una parte del report per scrivere una nota.';
    clearHover();
    if (!enabled) selected?.removeAttribute('data-ui-selected');
    else selected?.setAttribute('data-ui-selected', '');
  }
  function crumb(element, text) {
    const button = document.createElement('button');
    button.textContent = text;
    button.title = labelOf(element);
    button.addEventListener('click', () => select(element));
    return button;
  }
  function select(element) {
    if (!element || !keyOf(element) || !canLeave()) return;
    selected?.removeAttribute('data-ui-selected');
    selected = element;
    element.setAttribute('data-ui-selected', '');
    const key = keyOf(element), saved = notes.find(n => n.key === key);
    $('panel').hidden = false; $('selection').hidden = false; $('list').hidden = $('fallback').hidden = true;
    $('heading').textContent = 'Elemento selezionato';
    $('key').textContent = key;
    $('label').textContent = labelOf(element) || 'Elemento senza descrizione';
    $('excerpt').textContent = currentText(element) || '(nessun testo)';
    $('comment').value = saved?.comment || '';
    $('proposed').value = saved?.proposedText || '';
    $('remove').disabled = !saved;
    const ancestors = [];
    for (let parent = parentKeyed(element); parent; parent = parentKeyed(parent)) ancestors.unshift(parent);
    $('ancestors').replaceChildren(...ancestors.map(parent => crumb(parent, keyOf(parent))));
    const children = Array.from(element.querySelectorAll('[data-ui-key]')).filter(child => parentKeyed(child) === element);
    $('children').replaceChildren(...children.map(child => crumb(child, keyOf(child) + ' · ' + labelOf(child))));
    dirty = false;
    status(saved ? 'Nota già salvata: puoi aggiornarla o eliminarla.' : 'Scrivi la modifica richiesta, e se vuoi il testo proposto.');
  }
  function save() {
    if (!selected?.isConnected) { status('Elemento non più presente: selezionalo di nuovo.'); return; }
    const comment = $('comment').value.trim(), proposed = $('proposed').value.trim();
    if (!comment && !proposed) { status('Scrivi una nota o un testo proposto. Per togliere la nota usa Elimina nota.'); return; }
    const key = keyOf(selected);
    const note = {
      key, label: labelOf(selected), currentText: currentText(selected),
      proposedText: proposed || null, comment, updatedAt: new Date().toISOString(),
    };
    const index = notes.findIndex(n => n.key === key);
    if (index >= 0) notes[index] = note; else notes.push(note);
    dirty = false; persist(); select(selected);
    status('Nota salvata (' + notes.length + ' in tutto). Usa Copia istruzioni per passarle all\'agente.');
  }
  function remove(key) {
    notes = notes.filter(n => n.key !== key); persist();
  }
  function showNotes() {
    if (!canLeave()) return;
    $('panel').hidden = false; $('heading').textContent = 'Note salvate';
    $('selection').hidden = $('fallback').hidden = true; $('list').hidden = false;
    $('list').replaceChildren();
    status(notes.length + (notes.length === 1 ? ' nota.' : ' note.'));
    if (!notes.length) {
      const p = document.createElement('p'); p.className = 'empty';
      p.textContent = 'Nessuna nota. Attiva Seleziona elemento e clicca una parte del report.';
      $('list').append(p);
    }
    for (const note of notes) {
      const card = document.createElement('div'); card.className = 'note';
      const open = document.createElement('button'); open.className = 'note-open';
      open.textContent = note.key + (note.label ? ' · ' + note.label : '');
      open.addEventListener('click', () => {
        const target = byKey(note.key);
        if (!target) { status('Elemento non presente in questa settimana: la nota resta.'); return; }
        mode(true); select(target); target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
      const del = document.createElement('button'); del.className = 'note-delete'; del.textContent = '×';
      del.title = 'Elimina nota'; del.setAttribute('aria-label', 'Elimina nota ' + note.key);
      del.addEventListener('click', () => { remove(note.key); showNotes(); status('Nota ' + note.key + ' eliminata.'); });
      const head = document.createElement('div'); head.className = 'note-head'; head.append(open, del);
      const body = document.createElement('p');
      body.textContent = (note.sourceWeek ? '[settimana ' + note.sourceWeek + '] ' : '') + (note.comment || '(solo testo proposto)') + (note.proposedText !== null ? '\nTesto proposto: ' + note.proposedText : '');
      card.append(head, body); $('list').append(card);
    }
  }
  function fallback(title, help, text) {
    $('panel').hidden = false; $('fallback').hidden = false;
    $('fallback-title').textContent = title; $('fallback-help').textContent = help;
    $('fallback-text').value = text; $('fallback-text').focus(); $('fallback-text').select();
  }
  const exportedText = () => instructions(notes);
  async function copy() {
    if (!canLeave()) return;
    const text = exportedText();
    try {
      await navigator.clipboard.writeText(text);
      if ($('panel').hidden) showNotes();
      status('Istruzioni copiate: incollale in chat all\'agente che modifica il report.');
    } catch {
      showNotes();
      fallback('Istruzioni da incollare in chat', 'Copia automatica non disponibile: seleziona e copia questo testo (Ctrl+C).', text);
      let copied = false;
      try { copied = document.execCommand('copy'); } catch { /* not supported */ }
      status(copied ? 'Istruzioni copiate (il testo è anche qui sotto).' : 'Copia automatica non disponibile: copia il testo qui sotto.');
    }
  }
  function exportNotes() {
    if (!canLeave()) return;
    const json = JSON.stringify({ schemaVersion: 1, kind: 'report-notes', week, notes }, null, 2);
    try {
      const url = URL.createObjectURL(new Blob([json], { type: 'application/json' }));
      const link = document.createElement('a');
      link.href = url; link.download = 'note-report-' + (week || 'settimana') + '.json';
      root.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      showNotes(); status('File delle note scaricato. Se il download non parte, copia il JSON qui sotto.');
    } catch { showNotes(); status('Download non disponibile: copia il JSON qui sotto.'); }
    fallback('Note in formato JSON', 'Salvalo in un file .json per reimportarlo con Importa note.', json);
  }
  function importNotes(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      let value, incoming;
      try { value = JSON.parse(String(reader.result)); incoming = validNotes(value); }
      catch { showNotes(); status('File non valido: serve un JSON esportato da questo editor.'); return; }
      // Keys are positional (evento-2 is the second event of its week): notes of another
      // week would land on different elements, so ask first and keep their week.
      const fileWeek = typeof value?.week === 'string' ? value.week : '';
      if (fileWeek && fileWeek !== week) {
        const ok = window.confirm(
          'Le note sono della settimana ' + fileWeek + ', l\'anteprima è della settimana ' + week + '.\n' +
          'Le chiavi sono per posizione (evento-1 è il primo evento della settimana): ' +
          'le note potrebbero finire su elementi diversi. Importarle comunque?'
        );
        if (!ok) { showNotes(); status('Importazione annullata: le note sono della settimana ' + fileWeek + '.'); return; }
        incoming = validNotes(incoming.map(note => ({ ...note, sourceWeek: note.sourceWeek || fileWeek })));
      }
      for (const note of incoming) {
        const index = notes.findIndex(n => n.key === note.key);
        if (index >= 0) notes[index] = note; else notes.push(note);
      }
      persist(); showNotes();
      const missing = incoming.filter(n => !byKey(n.key)).length;
      status(incoming.length + ' note importate' + (missing ? ', ' + missing + ' su elementi assenti in questa settimana.' : '.'));
    };
    reader.onerror = () => status('Lettura del file non riuscita.');
    reader.readAsText(file);
  }

  // ----------------------------------------------------------------- events
  function targetAt(event) {
    let target = keyed(event.target);
    if (target && event.altKey) target = parentKeyed(target) || target;
    return target;
  }
  const outside = event => !event.composedPath().includes(host);
  let pointed = null; // last node under the pointer: Alt pressed or released updates the hover
  function hover(node, altKey) {
    clearHover();
    const target = targetAt({ target: node, altKey });
    if (!target) return;
    hovered = target; hovered.setAttribute('data-ui-hover', '');
    const box = target.getBoundingClientRect();
    $('hover-label').textContent = keyOf(target) + ' · ' + labelOf(target);
    $('hover-label').style.left = Math.max(8, Math.min(box.left, innerWidth - 420)) + 'px';
    $('hover-label').style.top = Math.max(8, box.top - 28) + 'px';
    $('hover-label').hidden = false;
  }
  document.addEventListener('pointerover', event => {
    if (!inspecting || !outside(event)) return;
    pointed = event.target; hover(pointed, event.altKey);
  }, true);
  document.addEventListener('click', event => {
    if (!inspecting || !outside(event)) return;
    event.preventDefault(); event.stopImmediatePropagation();
    clearHover(); select(targetAt(event));
  }, true);
  document.addEventListener('pointerdown', event => {
    if (inspecting && outside(event)) { event.preventDefault(); event.stopImmediatePropagation(); }
  }, true);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') { mode(false); if (canLeave()) $('panel').hidden = true; }
    else if (event.key === 'Alt' && inspecting && pointed) { event.preventDefault(); hover(pointed, true); }
  }, true);
  document.addEventListener('keyup', event => {
    if (event.key === 'Alt' && inspecting && pointed) hover(pointed, false);
  }, true);
  $('mode').addEventListener('click', () => mode(!inspecting));
  $('notes').addEventListener('click', showNotes);
  $('close').addEventListener('click', () => { if (canLeave()) { $('panel').hidden = true; mode(false); } });
  $('save').addEventListener('click', save);
  $('discard').addEventListener('click', () => { dirty = false; if (selected?.isConnected) select(selected); else showNotes(); });
  $('remove').addEventListener('click', () => {
    if (!selected) return;
    const key = keyOf(selected); dirty = false; remove(key); select(selected); status('Nota ' + key + ' eliminata.');
  });
  $('copy').addEventListener('click', copy);
  $('export').addEventListener('click', exportNotes);
  $('import').addEventListener('click', () => { if (canLeave()) $('import-file').click(); });
  $('import-file').addEventListener('change', event => { importNotes(event.target.files?.[0]); event.target.value = ''; });
  for (const id of ['comment', 'proposed']) $(id).addEventListener('input', () => { dirty = true; });
  // Read-only hook for automated checks (headless browser).
  window.reportEditor = Object.freeze({ notes: () => notes.map(n => ({ ...n })), instructions: exportedText });
  persist();
})();
