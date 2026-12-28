'use strict';

(() => {
  let token = location.hash.slice(1);
  history.replaceState(null, '', location.pathname + location.search);
  const tabId = crypto.randomUUID();
  let announced = false;
  const $ = id => document.getElementById(id);
  const on = (id, fn) => $(id).addEventListener('click', fn);
  const text = (id, value) => { $(id).textContent = value; };
  const element = (tag, content, className) => {
    const node = document.createElement(tag);
    if (content !== undefined) node.textContent = content;
    if (className) node.className = className;
    return node;
  };
  const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
  const num = n => String(n).padStart(2, '0');
  const scoreText = p => p ? `${Math.round(p.score * 100)} %` : '—';
  const clock = ms => {
    const s = Math.max(0, Math.floor(ms / 1000));
    const h = Math.floor(s / 3600);
    return `${h ? `${h}:` : ''}${num(Math.floor(s / 60) % 60)}:${num(s % 60)}`;
  };
  const labels = {
    pending: 'Pendiente', accepted: 'Aceptada', corrected: 'Corregida', manual: 'Manual',
    doubt: 'Duda', ignored: 'Ignorada', rejected: 'Descartada'
  };
  const styles = getComputedStyle(document.documentElement);
  const colors = Object.fromEntries([...Object.keys(labels), 'selection'].map(k =>
    [k, styles.getPropertyValue(`--${k}`).trim()]));
  const confirmed = o => ['manual', 'accepted', 'corrected'].includes(o.status);
  const uncertain = o => ['doubt', 'ignored'].includes(o.status);
  const needsReview = o => o.status === 'pending' || uncertain(o);
  const low = p => p && (p.suspect || p.score < .5);
  const color = (o, p) => colors[o.status === 'pending' && low(p) ? 'doubt' : o.status];
  const statusLabel = o => o.category === 'other' ? 'Otro · excl.' : labels[o.status];
  const isFull = row => ['Exhaustiva', 'Sin botellas'].includes(row.decision);
  const imageFields = ['decision', 'occlusion', 'truncated', 'lighting', 'note'];
  const filters = ['stateFilter', 'scoreFilter', 'modelFilter'];
  const canvas = $('canvas');
  const ctx = canvas.getContext('2d');
  const view = { x: 0, y: 0, scale: 1, w: 0, h: 0, ratio: 1, fitted: true };
  let batch, current, index = -1;
  let ended = false, locked = false, loading = false, polling = false, loadFailed = false, holding = false;
  let statusError = '', saveEpoch = 0, statusTimer, saveTimer, toastTimer, timeTimer;
  let selection = new Set(), anchor, visibleIds = [];
  let tool = 'select', drag, space = false, hidden = false, frame;
  let lastActivity = performance.now(), lastTick = lastActivity;
  let activeTab = 'objects';
  const canEdit = () => current && !locked && !ended && !statusError && !$('dialog').open;
  const prediction = o => current.predictions.get(o.id);
  const ordinal = id => `#${num(current.row.objects.findIndex(o => o.id === id) + 1)}`;
  const selected = () => current ? current.row.objects.filter(o => selection.has(o.id)) : [];
  const item = () => batch?.items[index];

  function toast(message) {
    clearTimeout(toastTimer);
    text('toast', message);
    $('toast').hidden = false;
    toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3200);
  }

  function stageMessage(message, retry = false) {
    $('stageMessage').hidden = !message;
    $('stageMessage').firstElementChild.textContent = message;
    $('retryLoad').hidden = !retry;
  }

  function releaseImage() {
    clearTimeout(saveTimer);
    cancelDrag();
    current?.photo.close();
    current = null;
    selection.clear();
    visibleIds = [];
    anchor = null;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    text('zoom', '—');
    tool = 'select';
    hidden = space = false;
    updateTool();
  }

  function finish(title, message) {
    if (ended) return;
    ended = true;
    token = '';
    clearInterval(statusTimer);
    clearInterval(timeTimer);
    clearTimeout(toastTimer);
    releaseImage();
    batch = null;
    if ($('dialog').open) $('dialog').close();
    $('dialogBody').replaceChildren();
    $('app').hidden = true;
    $('app').inert = true;
    for (const id of ['list', 'duplicateList', 'photo', 'detail', 'imagePanel']) $(id).replaceChildren();
    text('endTitle', title);
    text('endMessage', message);
    $('end').hidden = false;
  }

  async function api(op, data = {}) {
    if (ended) throw new Error('Sesión cerrada.');
    let response;
    try {
      response = await fetch('/api', {
        method: 'POST', cache: 'no-store', redirect: 'error',
        signal: AbortSignal.timeout(op === 'status' ? 8000 : 60000),
        headers: { 'Content-Type': 'application/json', 'X-Session': token, 'X-Tab': tabId },
        body: JSON.stringify({ op, ...data })
      });
    } catch {
      throw new Error('No se pudo conectar con el servidor local.');
    }
    if ([403, 410].includes(response.status)) {
      finish('Sesión finalizada', 'Acceso denegado o sesión caducada. Abre un enlace de sesión válido.');
      throw new Error('Sesión finalizada.');
    }
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      const failure = new Error(error?.error || `Error del servidor (${response.status}).`);
      failure.invalid = [400, 409].includes(response.status);
      throw failure;
    }
    if (op === 'photo') return response.blob();
    const value = await response.json();
    if (value.error) throw new Error(value.error);
    return value;
  }

  function countObjects(row) {
    const counts = Object.fromEntries(Object.keys(labels).map(k => [k, 0]));
    for (const o of row.objects) counts[o.status]++;
    return counts;
  }

  function renderBatch() {
    if (!batch || ended) return;
    const total = batch.items.length;
    const done = batch.items.filter((v, i) => i === index && current ? current.row.done : v.done).length;
    const busy = batch.items.filter(v => v.state === 'waiting' || v.state === 'running').length;
    text('batch', `Lote ${batch.batch}`);
    $('batch').title = $('batch').textContent;
    text('progressText', `${done} / ${total}`);
    $('progress').max = total || 1;
    $('progress').value = done;
    $('progress').title = `${done} cerradas · ${total-done} pendientes · ${busy} en preparación`;
    const ready = batch.items.filter(v => v.state === 'ready').length;
    const proposals = batch.items.reduce((a, v) => a + v.count, 0);
    text('modelState', `YOLOX-S + NanoDet · ${ready}/${total} IA\n${proposals} propuestas · ${total-done} fotos pendientes`);
    const share = batch.export_bytes / batch.export_limit;
    $('modelState').title = `Tamaño guardado: ${(batch.export_bytes / 1048576).toFixed(2)} MiB de 16 MiB.`;
    if (share >= .85) {
      text('modelState', `Entrega al ${Math.ceil(share * 100)} % de capacidad\n${total-done} fotos pendientes`);
      $('modelState').style.color = colors.doubt;
    } else $('modelState').style.color = '';
    $('export').disabled = total === 0 || done !== total || !!current?.error;
    $('export').title = $('export').disabled ? 'Cierra y guarda todas las imágenes para exportar' : 'Terminar y exportar el lote';
    $('prev').disabled = index <= 0;
    $('next').disabled = index + 1 >= total;
    $('hold').disabled = index < 0;
    $('photo').disabled = !total;
    const options = $('photo').options;
    if (options.length > total) options.length = total;
    const states = { running: 'Procesando', waiting: 'En cola', ready: 'Abierta', error: 'Error' };
    batch.items.forEach((v, i) => {
      const opt = options[i] || new Option('', String(i));
      const closed = i === index && current ? current.row.done : v.done;
      const decision = i === index && current ? current.row.decision : v.decision;
      const caption = `${num(i + 1)} · ${v.code} · ${closed ? `✓ ${decision}` : v.rev ? 'En revisión' : states[v.state]}`;
      if (opt.text !== caption) opt.text = caption;
      if (!options[i]) $('photo').add(opt);
    });
    $('photo').selectedIndex = index;
    $('photo').title = options[index]?.text || '';
    text('metadata', item() ? `${item().w} × ${item().h} · IA ${(item().ms / 1000).toFixed(2)} s` : '');
    updateSaveState();
    renderTimes();
  }

  function renderCounts() {
    const counts = current && countObjects(current.row);
    $('counts').replaceChildren();
    if (!counts) return;
    const short = { pending: 'Pend.', accepted: 'Acept.', corrected: 'Corr.', manual: 'Man.', doubt: 'Duda', ignored: 'Ign.', rejected: 'Desc.' };
    for (const key of Object.keys(labels)) {
      if (!counts[key] && ['ignored', 'doubt'].includes(key)) continue;
      const tag = element('span');
      tag.title = `${labels[key]}: ${counts[key]}`;
      tag.setAttribute('aria-label', tag.title);
      const dot = element('i', '', 'dot');
      dot.style.color = colors[key];
      tag.append(dot, element('strong', counts[key]), element('span', short[key], 'long'));
      $('counts').append(tag);
    }
  }

  function trackTime() {
    const now = performance.now();
    if (current && !statusError && !document.hidden && document.hasFocus()) {
      current.delta += Math.max(0, Math.min(now, lastActivity + 30000) - lastTick);
    }
    lastTick = now;
  }

  function renderTimes() {
    if (!batch || ended) return;
    trackTime();
    const extra = current?.delta || 0;
    const total = batch.items.reduce((ms, v, i) => ms + (current && i === index ? current.ms : v.active_ms || 0), 0);
    text('elapsed', `${clock((current?.ms ?? item()?.active_ms ?? 0) + extra)} / ${clock(total + extra)}`);
    const remaining = batch.expires * 1000 - Date.now();
    $('expires').classList.toggle('soon', remaining < 300000);
    text('expires', `Sesión ${clock(remaining)}`);
    if (remaining <= 0) finish('Acceso vencido', 'El último guardado se conserva en custodia.');
  }

  function updateSaveState() {
    if (ended) return;
    const bad = current?.error || statusError;
    const dirty = current && current.seq !== current.saved;
    $('save').disabled = !current;
    $('save').dataset.state = bad ? 'error' : dirty ? 'dirty' : 'ok';
    text('saveText', current?.error ? 'Sin guardar' : current?.saving ? 'Guardando…' :
      dirty ? 'Cambios' : current ? 'Guardado' : 'Sin cambios');
    $('warning').hidden = !bad;
    $('warning').firstElementChild.textContent = current?.error
      ? `Cambios sin guardar. ${current.error} Conserva esta pestaña abierta.` : statusError;
    $('retrySave').textContent = current?.error ? 'Reintentar guardado' : 'Reconectar';
  }

  // Solo hay una petición de escritura en vuelo. Las ediciones posteriores forman
  // otra instantánea con la revisión que devuelve la escritura anterior.
  async function drain(c) {
    while (c.seq !== c.saved && !ended && !holding) {
      trackTime();
      // Replaying the exact same request is safe even if only its response
      // was lost. Keep subsequent edits separate until the revision is known.
      c.outbox ??= { seq: c.seq, request: {
        i: c.i, rev: c.rev, row: structuredClone(c.row),
        active_ms: clamp(Math.floor(c.delta), 0, 3600000), action: c.action.slice(0, 80)
      } };
      const {seq, request} = c.outbox;
      const {row, active_ms: delta} = request;
      const result = await api('save', request);
      if (ended) return;
      c.outbox = null;
      c.rev = result.rev;
      c.saved = seq;
      c.delta -= delta;
      c.ms += delta;
      saveEpoch++;
      Object.assign(batch.items[c.i], { rev: c.rev, done: row.done, decision: row.decision, active_ms: c.ms });
    }
  }

  async function flush() {
    clearTimeout(saveTimer);
    const c = current;
    if (!c || ended || holding) return;
    if (!c.saving && c.seq !== c.saved) {
      c.error = '';
      c.saving = drain(c).catch(error => {
        if (error.invalid) c.outbox = null;
        c.error = error.message;
        throw error;
      }).finally(() => {
        c.saving = null;
        renderBatch();
      });
      updateSaveState();
    }
    await c.saving;
  }

  function changed(action) {
    current.seq++;
    current.action = action;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => flush().catch(() => {}), 500);
    updateSaveState();
  }

  async function saveNow() {
    if (locked || ended || !current) return;
    try {
      await flush();
      if (!ended) toast('Cambios guardados');
    } catch { /* El aviso de guardado permanece visible hasta el siguiente intento. */ }
  }

  async function withSave(task) {
    if (locked || ended) return;
    locked = true;
    $('app').inert = true;
    cancelDrag();
    try {
      await flush();
      if (!ended) await task();
    } catch (error) {
      if (!ended && !current?.error) toast(error.message);
    } finally {
      locked = false;
      if (!ended) {
        $('app').inert = false;
        renderBatch();
        if (!current) loadImage();
      }
    }
  }

  async function poll() {
    if (polling || ended) return;
    polling = true;
    const epoch = saveEpoch;
    try {
      const status = await api('status');
      if (ended || holding || epoch !== saveEpoch) return;
      if (status.closed) {
        finish('Sesión cerrada', 'Puedes cerrar esta pestaña.');
        return;
      }
      batch = status;
      if (current && !current.saving && item()?.rev !== current.rev) {
        // A lost save response is retried using its immutable payload.
        if (!current.outbox || current.rev + 1 !== item()?.rev) {
          throw new Error('Cambió la revisión en disco. Conserva esta pestaña y comprueba la sesión.');
        }
      }
      $('viewer').style.visibility = '';
      $('sidebar').style.visibility = '';
      statusError = '';
      if (index < 0 && batch.items.length) index = clamp(status.last || 0, 0, batch.items.length - 1);
      $('app').inert = locked;
      renderBatch();
      if (!current) loadImage();
    } catch (error) {
      if (!ended) {
        statusError = error.message;
        cancelDrag();
        // Cover private material until we can confirm the lease again.
        $('viewer').style.visibility = 'hidden';
        $('sidebar').style.visibility = 'hidden';
        $('app').inert = locked;
        updateSaveState();
        if (!batch) stageMessage('No se ha podido abrir el lote.', true);
      }
    } finally {
      polling = false;
    }
  }

  async function loadImage() {
    if (current || loading || loadFailed || locked || ended) return;
    if (!item()) return stageMessage('No hay imágenes disponibles.');
    if (item().state !== 'ready') {
      const messages = { waiting: 'Imagen en cola…', running: 'Generando propuestas…', error: 'Error al preparar la imagen.' };
      stageMessage(messages[item().state], item().state === 'error');
      return;
    }
    const i = index;
    loading = true;
    stageMessage('Cargando fotografía…');
    try {
      const [data, blob] = await Promise.all([api('load', { i }), api('photo', { i })]);
      if (ended || holding || i !== index) return;
      const photo = await createImageBitmap(blob);
      if (ended || holding || i !== index) { photo.close(); return; }
      if (photo.width !== item().w || photo.height !== item().h) {
        photo.close();
        throw new Error('Las dimensiones de la fotografía no coinciden con el lote.');
      }
      current = {
        i, photo, rev: data.rev, row: data.row, predictions: new Map(data.predictions.map(p => [p.id, p])),
        seq: 0, saved: 0, undo: [], redo: [], ms: item().active_ms || 0, delta: 0, zone: -1
      };
      lastActivity = lastTick = performance.now();
      stageMessage('');
      fit();
      render();
      if (!announced) requestAnimationFrame(() => {
        if (current && !ended) api('visible').then(() => { announced = true; }).catch(() => {});
      });
    } catch (error) {
      if (!ended && index === i) {
        loadFailed = true;
        stageMessage(`No se pudo abrir la imagen. ${error.message}`, true);
      }
    } finally {
      loading = false;
      if (!ended && i !== index) loadImage();
    }
  }

  function navigate(i) {
    $('photo').selectedIndex = index;
    if (!batch?.items[i] || i === index || locked || ended) return;
    withSave(() => {
      releaseImage();
      index = i;
      loadFailed = false;
      resetFilters();
      setTab('objects');
      stageMessage('Cargando fotografía…');
      render();
    });
  }

  function snapshot() {
    return { row: structuredClone(current.row), ids: [...selection] };
  }

  function remember() {
    current.undo.push(snapshot());
    if (current.undo.length > 100) current.undo.shift();
    current.redo.length = 0;
  }

  function reopen() {
    current.row.done = false;
    current.row.swept = false;
  }

  function edit(action, modify, field = '') {
    if (!canEdit()) return;
    const wasClosed = current.row.done;
    if (!field || field !== current.typing) remember();
    current.typing = field;
    modify();
    reopen();
    changed(action);
    if (field) {
      renderImage();
      renderBatch();
      updateHistory();
    } else render();
    if (wasClosed) toast('La edición ha reabierto la imagen.');
  }

  function updateHistory() {
    $('undo').disabled = !current?.undo.length;
    $('redo').disabled = !current?.redo.length;
  }

  function historyStep(back) {
    if (!canEdit()) return;
    cancelDrag();
    const from = back ? current.undo : current.redo;
    if (!from.length) return;
    const to = back ? current.redo : current.undo;
    to.push(snapshot());
    const state = from.pop();
    current.row = state.row;
    selection = new Set(state.ids);
    current.typing = '';
    reopen();
    changed(back ? 'Deshacer' : 'Rehacer');
    render();
    revealSelection();
  }

  function setTab(tab) {
    activeTab = tab;
    for (const name of ['objects', 'image']) {
      $(`${name}Tab`).setAttribute('aria-pressed', String(name === tab));
      $(`${name}Panel`).hidden = name !== tab;
    }
    renderImage();
  }

  function togglePanel(show) {
    $('sidebar').hidden = !show;
    $('collapse').setAttribute('aria-expanded', String(show));
  }

  function resetFilters() {
    for (const id of filters) $(id).value = '';
  }

  function matches(o, p) {
    const [state, confidence, model] = filters.map(id => $(id).value);
    if (model && model !== (p?.model || 'manual')) return false;
    if (confidence && (!p || confidence !== (p.score < .5 ? 'low' : p.score < .8 ? 'mid' : 'high'))) return false;
    if (state === 'review') return needsReview(o);
    if (state === 'other') return o.category === 'other';
    if (state === 'duplicate') return !!p?.duplicates.length;
    if (state === 'overlap') return !!p?.suspect;
    if (state === 'small') return (o.box[3] - o.box[1]) * 8 <= current.photo.height;
    if (state === 'both') return !!p?.duplicates.some(q => q.model !== p.model);
    return !state || state === o.status;
  }

  function renderList() {
    const nodes = document.createDocumentFragment();
    visibleIds = [];
    for (const id of filters) $(id).classList.toggle('filtered', !!$(id).value);
    const objects = current?.row.objects || [];
    objects.forEach((o, i) => {
      const p = prediction(o);
      if (!matches(o, p)) return;
      visibleIds.push(o.id);
      const row = element('div', undefined, `object${selection.has(o.id) ? ' selected' : ''}`);
      const button = element('button', undefined, 'item');
      button.setAttribute('aria-pressed', String(selection.has(o.id)));
      const dot = element('i', '', 'dot');
      dot.style.color = color(o, p);
      const name = element('span', statusLabel(o));
      if (p?.duplicates.length) {
        const duplicate = element('b', ` +${p.duplicates.length}`, 'duplicate');
        duplicate.title = `${p.duplicates.length} propuestas duplicadas`;
        name.append(duplicate);
      }
      button.append(dot, element('span', `#${num(i + 1)}`), name,
        element('span', p?.model || 'Humana', 'model'),
        element('span', scoreText(p), low(p) ? 'confidence low' : 'confidence'));
      button.title = [statusLabel(o), p?.method, p?.suspect ? 'Revisar detección' : '', o.reason, o.note].filter(Boolean).join(' · ');
      button.onclick = e => selectObject(o.id, e, true);
      const center = element('button', undefined, 'flat');
      center.title = `Centrar y ampliar #${num(i + 1)}`;
      center.setAttribute('aria-label', center.title);
      center.append($('center').firstElementChild.cloneNode(true));
      center.onclick = () => { selectIds([o.id]); centerSelection(); };
      row.append(button, center);
      nodes.append(row);
    });
    if (!visibleIds.length) {
      const message = !current ? 'Esperando imagen…' : objects.length ? 'Sin coincidencias' : 'Sin detecciones. Usa N para dibujar.';
      nodes.append(element('p', message, 'emptyList'));
    }
    $('list').replaceChildren(nodes);
    text('objectCount', objects.length);
    text('visibleCount', `${visibleIds.length} de ${objects.length}`);
    $('selectAll').disabled = !visibleIds.length;
    $('clear').disabled = !selection.size;
  }

  function renderDetail() {
    const objects = selected();
    $('detail').hidden = !objects.length;
    $('emptyDetail').hidden = !!objects.length;
    if (!objects.length) return;
    const single = objects.length === 1;
    const [o] = objects;
    const p = prediction(o);
    text('selectionTitle', single ? `${ordinal(o.id)} · ${statusLabel(o)}` : `${objects.length} seleccionadas`);
    const [x, y, x2, y2] = o.box;
    const source = p ? `${p.model} · ${scoreText(p)} · ${p.method}${p.suspect ? ' · Revisar' : ''}` : 'Origen manual';
    text('source', single ? `${o.category === 'other' ? 'Otro' : 'Botella'} · ${source} · ${x2 - x} × ${y2 - y} px` : 'Las acciones se aplican a toda la selección.');
    $('source').title = single ? `Caja [${o.box.join(', ')}]` : '';
    $('copy').disabled = !single;
    $('objectNoteLabel').hidden = !single;
    if ($('objectNote').value !== o.note) $('objectNote').value = o.note;
    $('changeReason').hidden = !single || !(uncertain(o) || o.status === 'rejected');
    text('changeReason', o.reason ? `Motivo: ${o.reason}` : 'Añadir motivo');
    $('changeReason').title = o.reason || 'Añadir motivo';
    $('duplicates').hidden = !single || !p?.duplicates.length;
    $('duplicateList').replaceChildren();
    if (!$('duplicates').hidden) {
      $('duplicates').querySelector('summary').textContent = `Duplicados del modelo (${p.duplicates.length})`;
      p.duplicates.forEach(d => {
        const row = element('div', undefined, 'duplicateRow');
        const description = `${d.model} · ${scoreText(d)} · ${d.method}`;
        const button = element('button', 'Recuperar');
        button.title = 'Crear un objeto manual a partir de este duplicado';
        button.onclick = () => createManual([...d.box], `Alternativa ${d.id} de ${ordinal(o.id)} · ${description}`);
        row.append(element('span', description), button);
        $('duplicateList').append(row);
      });
    }
  }

  function revealSelection() {
    const i = visibleIds.findIndex(id => selection.has(id));
    if (i !== -1) $('list').children[i]?.scrollIntoView({ block: 'nearest' });
  }

  function selectIds(ids) {
    if (!canEdit()) return;
    selection = new Set(ids);
    current.typing = '';
    if (selection.size) setTab('objects');
    $('duplicates').open = false;
    $('detail').scrollTop = 0;
    renderList();
    renderDetail();
    revealSelection();
    draw();
  }

  function selectObject(id, e, fromList = false) {
    const start = visibleIds.indexOf(anchor);
    const end = visibleIds.indexOf(id);
    if (fromList && e.shiftKey && start >= 0 && end >= 0) {
      selectIds(visibleIds.slice(Math.min(start, end), Math.max(start, end) + 1));
    } else {
      anchor = id;
      if (e.shiftKey || e.metaKey || e.ctrlKey) {
        const ids = new Set(selection);
        if (ids.has(id)) ids.delete(id);
        else ids.add(id);
        selectIds(ids);
      } else selectIds([id]);
    }
    if (fromList) revealLayers(selected());
  }

  function cycle(step) {
    if (!canEdit() || !visibleIds.length) return;
    const rows = current.row.objects;
    let i = rows.findIndex(o => selection.has(o.id));
    if (i < 0 && step < 0) i = 0;
    const ids = new Set(visibleIds);
    const candidates = Array.from({length: rows.length}, (_, k) =>
      rows[(i + step * (k + 1) + rows.length * 2) % rows.length]).filter(o => ids.has(o.id));
    anchor = (candidates.find(o => o.status === 'pending') || candidates[0]).id;
    selectIds([anchor]);
    centerSelection();
  }

  function acceptedStatus(o) {
    const p = prediction(o);
    if (!p) return 'manual';
    return o.box.every((v, i) => v === p.box[i]) ? 'accepted' : 'corrected';
  }

  function changeStatus(status, reason = '', category = 'bottle', verified = false) {
    const objects = selected();
    if (!objects.length) return;
    if (objects.length > 1 && status === 'accepted' && !verified) {
      const risky = objects.filter(o => low(prediction(o)) || uncertain(o) || o.status === 'rejected').length;
      const filtered = objects.filter(o => !visible(o) || !matches(o, prediction(o))).length;
      openDialog(`Aceptar ${objects.length} cajas`, [
        element('p', `Se confirmará cada caja seleccionada como botella. ${risky} con aviso, duda o descarte previo. ${filtered} ocultas por filtros o capas.`),
        element('p', 'Comprueba que cada caja corresponda a una botella distinta antes de continuar.')
      ], 'Aceptar selección', () => changeStatus(status, reason, category, true));
      return;
    }
    edit(status === 'restore' ? 'Restaurar' : category === 'other' ? 'Excluir otro' : labels[status], () => {
      for (const o of objects) {
        if (status === 'restore') {
          const p = prediction(o);
          if (p) o.box = [...p.box];
          o.status = p ? 'pending' : 'manual';
        } else o.status = status === 'accepted' ? acceptedStatus(o) : status;
        o.category = category;
        o.reason = reason;
      }
    });
    if ($('autoNext').checked && status === 'accepted' && objects.length === 1 &&
        current.row.objects.some(o => o.status === 'pending' && visibleIds.includes(o.id))) cycle(1);
  }

  function askReason(status, other = false) {
    if (!canEdit() || !selection.size) return;
    const required = status === 'rejected';
    const action = other ? 'Excluir como otro' : ({ rejected: 'Descartar', ignored: 'Ignorar', doubt: 'Marcar duda' })[status];
    const field = element('textarea');
    field.maxLength = 250;
    field.rows = 3;
    field.placeholder = required ? 'Indica el motivo' : 'Obligatorio antes de cerrar la imagen';
    const [o] = selected();
    if (selection.size === 1 && o.status === status && (o.category === 'other') === other) field.value = o.reason;
    const label = element('label', 'Motivo');
    label.append(field);
    const description = other ? 'Se clasificará la selección como «Otro» y quedará excluida.' :
      `${selection.size} objeto(s) seleccionado(s).`;
    const shortcuts = element('div', undefined, 'moreActions');
    for (const reason of (required ? ['Otra clase', 'Duplicado', 'Reflejo', 'Sin objeto'] :
        ['Clase dudosa', 'Oclusión', 'Desenfoque', 'Reflejo'])) {
      const option = element('button', reason);
      option.onclick = () => { field.value = reason; field.oninput(); field.focus(); };
      shortcuts.append(option);
    }
    openDialog(action, [element('p', description), shortcuts, label], action, () => {
      changeStatus(status, field.value.trim(), other ? 'other' : 'bottle');
    });
    field.oninput = () => { $('confirm').disabled = required && !field.value.trim(); };
    field.oninput();
    field.focus();
  }

  function createManual(box, note = '') {
    if (!canEdit()) return;
    if (current.row.objects.length >= 1500) return toast('Máximo de 1500 regiones. Conserva la foto como parcial.');
    const o = {
      id: `m-${crypto.randomUUID()}`, box, status: 'manual', category: 'bottle',
      reason: '', note: note.slice(0, 250)
    };
    resetFilters();
    setTab('objects');
    revealLayers([o]);
    edit('Crear objeto manual', () => {
      current.row.objects.push(o);
      selection = new Set([o.id]);
      anchor = o.id;
    });
    setTool('select');
    revealSelection();
  }

  function duplicate() {
    if (selection.size !== 1 || !canEdit()) return;
    const [o] = selected();
    const [x1, y1, x2, y2] = o.box;
    const distance = Math.max(1, Math.round(14 / view.scale));
    const offset = (a, b, max) => b + distance <= max ? distance : -Math.min(distance, a);
    const dx = offset(x1, x2, current.photo.width);
    const dy = offset(y1, y2, current.photo.height);
    createManual([x1 + dx, y1 + dy, x2 + dx, y2 + dy]);
  }

  function closureErrors(row) {
    const errors = [];
    if (!row.decision) errors.push('Elige una decisión de cierre.');
    if (!row.occlusion || !row.truncated || !row.lighting) errors.push('Completa oclusión, truncamiento e iluminación.');
    if (row.decision === 'Exhaustiva' && !row.objects.some(confirmed)) errors.push('Sin cajas, comprueba la ausencia y elige «Sin botellas».');
    const boxes = row.objects.filter(confirmed).map(o => o.box.join(','));
    if (new Set(boxes).size !== boxes.length) errors.push('Hay cajas confirmadas idénticas.');
    if (boxes.length > 500) errors.push('Se admiten hasta 500 botellas por foto.');
    const unresolved = row.objects.filter(needsReview).length;
    const missing = row.objects.filter(o =>
      (o.status === 'rejected' || (uncertain(o) && !o.note.trim())) && !o.reason.trim()).length;
    if (missing) errors.push(`Falta el motivo en ${missing} objeto(s).`);
    if (isFull(row) && unresolved) errors.push(`Resuelve ${unresolved} objeto(s) pendientes, dudosos o ignorados.`);
    if (row.decision === 'Sin botellas' && row.objects.some(confirmed)) errors.push('Aún hay botellas confirmadas.');
    if (row.decision && !isFull(row) && !row.note.trim()) errors.push('Explica el motivo en la nota de la imagen.');
    return errors;
  }

  function renderImage() {
    const row = current?.row;
    const done = !!row?.done;
    text('imageState', row ? (done ? 'Cerrada' : 'Abierta') : '—');
    $('imageState').classList.toggle('done', done);
    text('imageCode', item()?.code || 'Imagen');
    text('imageMeta', item() ? `${item().w} × ${item().h} px · PTS ${item().pts}` : '');
    updateZones();
    for (const key of imageFields) {
      $(key).disabled = !row;
      if ($(key).value !== (row?.[key] || '')) $(key).value = row?.[key] || '';
    }
    $('review').disabled = !row;
    text('review', activeTab === 'objects' ? (done ? 'Ver cierre de imagen' : 'Revisar imagen') :
      done ? 'Reabrir imagen' : 'Cerrar imagen');
    const errors = row ? closureErrors(row) : [];
    text('decisionHelp', !row?.decision ? 'La decisión se guarda cuando tú la indicas.' :
      isFull(row) ? 'Deberás confirmar la revisión de las zonas sin detecciones.' : 'La nota de la imagen es obligatoria.');
    $('checklist').hidden = !row;
    $('checklist').classList.toggle('invalid', !!errors.length);
    text('checklist', done ? `Imagen cerrada · ${row.decision}${row.swept ? '\nZonas sin detecciones revisadas.' : ''}` :
      errors.join('\n') || 'Lista para confirmar el cierre.');
  }

  function reviewImage() {
    if (!canEdit()) return;
    if (activeTab === 'objects') { setTab('image'); return; }
    const row = current.row;
    if (row.done) {
      reopen();
      changed('Reabrir imagen');
      render();
      return;
    }
    const errors = closureErrors(row);
    if (errors.length) {
      $('checklist').scrollIntoView({ block: 'nearest' });
      toast(errors[0]);
      return;
    }
    const body = [element('p', `${item().code} · ${row.decision} · ${row.objects.filter(confirmed).length} botella(s) confirmada(s).`)];
    const sweep = element('input');
    if (isFull(row)) {
      sweep.type = 'checkbox';
      const label = element('label', undefined, 'sweep');
      label.append(sweep, 'He revisado toda la fotografía, incluidas las zonas sin detecciones, y confirmo que no quedan botellas por marcar.');
      body.push(label);
    }
    openDialog('Confirmar cierre', body, 'Cerrar imagen', () => {
      if (isFull(row) && !sweep.checked) return;
      row.swept = isFull(row) && sweep.checked;
      row.done = true;
      changed(`Cerrar imagen: ${row.decision}`);
      render();
      withSave(() => toast('Imagen cerrada y guardada'));
    });
    $('confirm').disabled = isFull(row);
    sweep.onchange = () => { $('confirm').disabled = !sweep.checked; };
  }

  function render() {
    renderBatch();
    renderCounts();
    renderList();
    renderDetail();
    renderImage();
    updateHistory();
    draw();
  }

  // La vista usa píxeles CSS. Solo al pintar se aplica la escala de la pantalla.
  const fitScale = () => Math.min(view.w / current.photo.width, view.h / current.photo.height);
  const toScreen = ([l, t, r, b]) => [
    view.x + l * view.scale, view.y + t * view.scale,
    view.x + r * view.scale, view.y + b * view.scale
  ];
  const toWorld = ({ x, y }) => ({ x: (x - view.x) / view.scale, y: (y - view.y) / view.scale });
  const pointer = event => {
    const rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };
  const layer = o => confirmed(o) ? 'showConfirmed' :
    ['ignored', 'rejected'].includes(o.status) ? 'showExcluded' : 'showPending';
  const visible = o => !hidden && $(layer(o)).checked;

  function revealLayers(objects) {
    hidden = false;
    for (const o of objects) $(layer(o)).checked = true;
    updateTool();
    draw();
  }

  function fit() {
    if (!current || !view.w || !view.h) return;
    current.zone = -1;
    updateZones();
    view.scale = fitScale();
    view.x = (view.w - current.photo.width * view.scale) / 2;
    view.y = (view.h - current.photo.height * view.scale) / 2;
    view.fitted = true;
    draw();
  }

  // The paths are independent of detector tiles. The next view overlaps its
  // neighbor and each row reverses direction, including the image edges.
  function zoneGrid() {
    const {width, height} = current.photo;
    const cols = Math.ceil(width / 900), rows = Math.ceil(height / 900);
    return {cols, rows, total: cols * rows, dx: width / cols, dy: height / rows};
  }

  function updateZones() {
    const i = current?.zone ?? -1;
    const total = current ? zoneGrid().total : 0;
    $('zone').disabled = $('whole').disabled = !current;
    $('previousZone').disabled = i <= 0;
    $('nextZone').disabled = !current || i === total - 1;
    text('zone', i < 0 ? 'Zonas' : `${i+1}/${total}`);
    text('nextZone', i < 0 ? 'Recorrer por zonas' : i === total - 1 ? 'Última zona' : 'Zona siguiente');
    text('zoneHelp', (i < 0 ? 'Usa H para ocultar cajas.' : `Zona ${i+1} de ${total} · F encaja la imagen.`)
      + ' El recorrido no confirma la revisión.');
  }

  function showZone(step) {
    if (!canEdit() || drag || !view.w || !view.h) return;
    const {cols, total, dx, dy} = zoneGrid();
    const i = current.zone < 0 ? (step < 0 ? total - 1 : 0) : current.zone + step;
    if (i < 0 || i >= total) return toast(i < 0 ? 'Primera zona' : 'Última zona · F para ver toda la foto');
    current.zone = i;
    const row = Math.floor(i / cols), col = row % 2 ? cols - 1 - i % cols : i % cols;
    view.scale = Math.min(view.w / dx, view.h / dy) / 1.2;
    view.x = view.w / 2 - (col + .5) * dx * view.scale;
    view.y = view.h / 2 - (row + .5) * dy * view.scale;
    view.fitted = false;
    updateZones();
    draw();
    canvas.focus({preventScroll: true});
  }

  function constrainView() {
    const w = current.photo.width * view.scale, h = current.photo.height * view.scale;
    const x = Math.min(42, w / 2), y = Math.min(42, h / 2);
    view.x = clamp(view.x, x - w, view.w - x);
    view.y = clamp(view.y, y - h, view.h - y);
  }

  function resize() {
    if (ended) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const ratio = window.devicePixelRatio || 1;
    if (w === view.w && h === view.h && ratio === view.ratio) return;
    view.x += (w - view.w) / 2;
    view.y += (h - view.h) / 2;
    Object.assign(view, { w, h, ratio });
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    if (!current) return;
    if (view.fitted) fit();
    else { constrainView(); draw(); }
  }

  function zoom(scale, pos = { x: view.w / 2, y: view.h / 2 }) {
    if (!current || drag) return;
    const world = toWorld(pos);
    view.scale = clamp(scale, fitScale() * .35, Math.max(12, fitScale() * 12));
    view.x = pos.x - world.x * view.scale;
    view.y = pos.y - world.y * view.scale;
    view.fitted = false;
    constrainView();
    draw();
  }

  function bounds(boxes) {
    return boxes.reduce((a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]),
      Math.max(a[2], b[2]), Math.max(a[3], b[3])]);
  }

  function centerSelection() {
    const objects = selected();
    if (!objects.length || drag) return;
    revealLayers(objects);
    const [l, t, r, b] = bounds(objects.map(o => o.box));
    view.scale = clamp(Math.min(view.w / (r - l), view.h / (b - t)) * .64,
      fitScale(), Math.max(8, fitScale() * 8));
    view.x = (view.w - (l + r) * view.scale) / 2;
    view.y = (view.h - (t + b) * view.scale) / 2;
    view.fitted = false;
    draw();
  }

  function handles([l, t, r, b]) {
    const x = (l + r) / 2, y = (t + b) / 2;
    return [[l,t,'nw'], [r,t,'ne'], [r,b,'se'], [l,b,'sw'],
      [x,t,'n'], [x,b,'s'], [l,y,'w'], [r,y,'e']];
  }

  function paintBox(o, i) {
    if (!visible(o)) return;
    const p = prediction(o);
    const active = selection.has(o.id);
    const box = toScreen(drag?.boxes?.get(o.id) || o.box);
    const [l, t, r, b] = box;
    if (r < 0 || b < 0 || l > view.w || t > view.h) return;
    const ink = active ? colors.selection : color(o, p);
    const w = r - l, h = b - t;
    const line = Number($('width').value);
    if (active) {
      ctx.fillStyle = `${ink}22`;
      ctx.fillRect(l, t, w, h);
    }
    if (['rejected', 'ignored'].includes(o.status)) ctx.setLineDash([6, 4]);
    ctx.lineWidth = line + 2;
    ctx.strokeStyle = '#090c1199';
    ctx.strokeRect(l, t, w, h);
    ctx.lineWidth = line;
    ctx.strokeStyle = ink;
    ctx.strokeRect(l, t, w, h);
    ctx.setLineDash([]);
    const parts = [];
    if ($('showLabels').checked) parts.push(`#${num(i + 1)}`);
    if ($('showScore').checked && p) parts.push(`${Math.round(p.score * 100)}%`);
    if (parts.length && (active || current.row.objects.length <= 25 || (w >= 52 && h >= 38))) {
      const label = parts.join(' · ');
      const width = Math.ceil(ctx.measureText(label).width) + 10;
      const x = clamp(l - line / 2, 0, view.w - width);
      const y = t > 21 ? t - 18 - line / 2 : Math.max(0, t + line / 2);
      ctx.fillStyle = ink;
      ctx.fillRect(x, y, width, 18);
      ctx.fillStyle = '#0c1118';
      ctx.fillText(label, x + 5, y + 13);
    }
    if (p?.duplicates.length) {
      ctx.fillStyle = colors.rejected;
      ctx.fillRect(r - 8, t, 8, 8);
    }
    if (active && tool === 'select') {
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = '#251835';
      ctx.fillStyle = '#e5cfff';
      for (const [x, y] of handles(box)) {
        ctx.fillRect(x - 3.5, y - 3.5, 7, 7);
        ctx.strokeRect(x - 3.5, y - 3.5, 7, 7);
      }
    }
  }

  function draw() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = null;
      if (!current || ended) return;
      const { photo, row } = current;
      const { x, y, scale, ratio, w, h } = view;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(photo, x, y, photo.width * scale, photo.height * scale);
      ctx.font = '600 11px -apple-system, BlinkMacSystemFont, sans-serif';
      for (const active of [false, true]) {
        row.objects.forEach((o, i) => { if (selection.has(o.id) === active) paintBox(o, i); });
      }
      if (drag?.newBox) {
        const [l, t, r, b] = toScreen(drag.newBox);
        ctx.strokeStyle = colors.manual;
        ctx.fillStyle = `${colors.manual}22`;
        ctx.lineWidth = Number($('width').value);
        ctx.fillRect(l, t, r - l, b - t);
        ctx.strokeRect(l, t, r - l, b - t);
      }
      text('zoom', `${Math.round(scale * 100)} %`);
    });
  }

  function hitTest(pos) {
    const { x, y } = pos;
    let best, area = Infinity;
    for (const o of current.row.objects) {
      if (!visible(o)) continue;
      const box = toScreen(o.box);
      const [l, t, r, b] = box;
      if (x < l - 6 || y < t - 6 || x > r + 6 || y > b + 6) continue;
      if (selection.has(o.id)) {
        for (const [hx, hy, handle] of handles(box)) {
          if (Math.hypot(x - hx, y - hy) < 6) return { o, handle };
        }
        const edge = Math.abs(l - x) <= 4 ? 'w' : Math.abs(r - x) <= 4 ? 'e' :
          Math.abs(t - y) <= 4 ? 'n' : Math.abs(b - y) <= 4 ? 's' : '';
        if (edge) return { o, handle: edge };
      }
      const size = (r - l) * (b - t);
      if (size <= area && x >= l - 2 && x <= r + 2 && y >= t - 2 && y <= b + 2) {
        best = { o };
        area = size;
      }
    }
    return best;
  }

  function moveBoxes(objects, dx, dy) {
    const [l, t, r, b] = bounds(objects.map(o => o.box));
    dx = clamp(dx, -l, current.photo.width - r);
    dy = clamp(dy, -t, current.photo.height - b);
    return new Map(objects.map(o => {
      const [x, y, x2, y2] = o.box;
      return [o.id, [x + dx, y + dy, x2 + dx, y2 + dy]];
    }));
  }

  function resizeBox(o, edge, dx, dy) {
    let [l, t, r, b] = o.box;
    if (edge.includes('w')) l = clamp(l + dx, 0, r - 1);
    if (edge.includes('e')) r = clamp(r + dx, l + 1, current.photo.width);
    if (edge.includes('n')) t = clamp(t + dy, 0, b - 1);
    if (edge.includes('s')) b = clamp(b + dy, t + 1, current.photo.height);
    return new Map([[o.id, [l, t, r, b]]]);
  }

  function commitGeometry(boxes) {
    const objects = selected().filter(o => boxes.has(o.id) && o.box.some((v, i) => v !== boxes.get(o.id)[i]));
    if (!objects.length) return;
    edit('Ajustar geometría', () => {
      for (const o of objects) {
        o.box = boxes.get(o.id);
        o.status = acceptedStatus(o);
        o.category = 'bottle';
        o.reason = '';
      }
    });
    revealLayers(objects);
  }

  function updateTool() {
    for (const button of document.querySelectorAll('[data-tool]')) {
      button.setAttribute('aria-pressed', String(button.dataset.tool === tool));
    }
    $('hide').setAttribute('aria-pressed', String(hidden));
    let hint = '';
    if (current) {
      if (space || tool === 'pan') hint = 'Arrastra para desplazar';
      else if (tool === 'new') hint = 'Dibuja una caja · Esc para cancelar';
      else if (hidden) hint = 'Cajas ocultas · H para mostrar';
    }
    text('modeHint', hint);
    $('modeHint').hidden = !hint;
    canvas.style.cursor = !current ? 'default' : drag?.type === 'pan' ? 'grabbing' :
      space || tool === 'pan' ? 'grab' : tool === 'new' ? 'crosshair' : 'default';
    draw();
  }

  function setTool(name) {
    cancelDrag();
    tool = name;
    if (tool === 'new') hidden = false;
    updateTool();
    canvas.focus({ preventScroll: true });
  }

  function cancelDrag() {
    if (!drag) return;
    const previous = drag;
    drag = null;
    if (canvas.hasPointerCapture(previous.pointerId)) canvas.releasePointerCapture(previous.pointerId);
    updateTool();
  }

  function pointerDown(e) {
    if (!canEdit() || drag || e.button > 1) return;
    e.preventDefault();
    canvas.focus({ preventScroll: true });
    const pos = pointer(e), start = toWorld(pos);
    const initial = { pointerId: e.pointerId, pos, start };
    if (e.altKey && !space && tool === 'select') {
      const hits = current.row.objects.filter(o => {
        const [l,t,r,b] = o.box;
        return visible(o) && start.x >= l && start.y >= t && start.x < r && start.y < b;
      });
      if (!hits.length) return toast('Sin cajas en ese punto.');
      const next = (hits.findIndex(o => selection.has(o.id)) + 1) % hits.length;
      selectIds([hits[next].id]);
      return toast(`Caja ${next+1} de ${hits.length} en este punto`);
    }
    if (space || tool === 'pan' || e.button === 1) {
      drag = { ...initial, type: 'pan', x: view.x, y: view.y };
    } else if (tool === 'new') {
      if (start.x < 0 || start.y < 0 || start.x > current.photo.width || start.y > current.photo.height) return;
      drag = { ...initial, type: 'new' };
    } else {
      const hit = hitTest(pos);
      if (!hit) { selectIds([]); return; }
      if (e.shiftKey || e.metaKey || e.ctrlKey) { selectObject(hit.o.id, e); return; }
      if (!selection.has(hit.o.id)) selectObject(hit.o.id, e);
      drag = { ...initial, type: 'edit', ...hit, objects: selected().filter(visible) };
    }
    canvas.setPointerCapture(e.pointerId);
    updateTool();
  }

  function pointerMove(e) {
    if (!canEdit()) return;
    const pos = pointer(e);
    if (!drag) {
      if (space || tool !== 'select') return;
      const hit = hitTest(pos);
      canvas.style.cursor = hit?.handle ? `${hit.handle}-resize` : hit ? 'move' : 'default';
      return;
    }
    if (drag.pointerId !== e.pointerId) return;
    const x = pos.x - drag.pos.x, y = pos.y - drag.pos.y;
    if (drag.type === 'pan') {
      view.x = drag.x + x;
      view.y = drag.y + y;
      view.fitted = false;
      constrainView();
    } else {
      if (!drag.moved && Math.hypot(x, y) < 3) return;
      drag.moved = true;
      if (drag.type === 'new') {
        const { start } = drag, end = toWorld(pos);
        const px = v => clamp(Math.round(v), 0, current.photo.width);
        const py = v => clamp(Math.round(v), 0, current.photo.height);
        drag.newBox = [px(Math.min(start.x, end.x)), py(Math.min(start.y, end.y)),
          px(Math.max(start.x, end.x)), py(Math.max(start.y, end.y))];
      } else {
        const dx = Math.round(x / view.scale), dy = Math.round(y / view.scale);
        drag.boxes = drag.handle ? resizeBox(drag.o, drag.handle, dx, dy) : moveBoxes(drag.objects, dx, dy);
      }
    }
    draw();
  }

  function pointerUp(e) {
    if (!drag || drag.pointerId !== e.pointerId) return;
    pointerMove(e);
    const { boxes, newBox, o, moved } = drag;
    cancelDrag();
    if (newBox) {
      if (newBox[0] < newBox[2] && newBox[1] < newBox[3]) createManual(newBox);
      else toast('La caja debe tener anchura y altura.');
    } else if (boxes) commitGeometry(boxes);
    else if (!moved && o) selectIds([o.id]);
  }

  function openDialog(title, body, accept, callback) {
    if ($('dialog').open || ended || locked) return;
    cancelDrag();
    space = false;
    updateTool();
    text('dialogTitle', title);
    $('dialogBody').replaceChildren(...body);
    $('cancel').hidden = !callback;
    text('confirm', accept);
    $('confirm').disabled = false;
    $('confirm').onclick = () => {
      $('dialog').close();
      callback?.();
    };
    $('dialog').showModal();
  }

  function help() {
    const guide = element('div', undefined, 'guide');
    const keys = [
      ['A / D', 'Aceptar / descartar con motivo'],
      ['Q / I / R / U', 'Duda / ignorar / reclasificar / restaurar'],
      ['E / N / B', 'Editar / dibujar / duplicar'],
      ['C / F / H', 'Centrar selección / encajar / ocultar cajas'],
      ['G / ⇧ G', 'Zona siguiente / anterior de la foto'],
      ['⌥ + clic', 'Elegir otra caja superpuesta'],
      ['Espacio', 'Mantener y arrastrar para desplazar'],
      ['Tab / ⇧ Tab', 'Pendiente siguiente / anterior en el visor'],
      ['← / →', 'Imagen anterior / siguiente'],
      ['⌥ + flechas', 'Mover 1 px (con ⇧, 10 px)'],
      ['⌘ Z / ⇧ ⌘ Z', 'Deshacer / rehacer'],
      ['⌘ S', 'Guardar ahora'],
      ['Esc / ?', 'Cancelar o deseleccionar / ver esta guía']
    ];
    for (const [key, description] of keys) guide.append(element('kbd', key), element('span', description));
    const legend = element('div', undefined, 'legend');
    for (const [key, label] of Object.entries({ ...labels, doubt: 'Duda / baja', rejected: 'Descarte / duplicado', selection: 'Selección' })) {
      const span = element('span', `● ${label}`);
      span.style.color = colors[key];
      legend.append(span);
    }
    openDialog('Guía de revisión', [
      element('p', 'Rueda o trackpad para ampliar bajo el cursor. Arrastra las esquinas o los bordes para ajustar y el interior para mover. ⇧ + clic añade cajas; en la lista, selecciona un intervalo.'),
      guide, element('hr'),
      element('p', 'Los filtros afectan a la lista. Usa Capas para cambiar la visibilidad en el visor. Ajustar una caja la confirma; editar una imagen cerrada la reabre.'),
      legend
    ], 'Entendido');
  }

  function endSession(op) {
    if (!batch || ended || locked) return;
    if (op === 'hold') {
      openDialog('Retener y salir', [
        element('p', `Se retendrá la foto ${num(index+1)} · ${item()?.code} y se suspenderá todo el lote. Se conserva lo ya guardado. Los cambios pendientes pueden perderse.`)
      ], 'Retener y salir', async () => {
        // A withdrawal must work even when the draft cannot be saved.
        holding = locked = true;
        clearInterval(statusTimer);
        clearTimeout(saveTimer);
        $('app').hidden = true;
        releaseImage();
        try {
          const result = await api('hold', {i: index});
          if (!result.ok) throw new Error();
          finish('Imagen retenida', 'Acceso al lote suspendido. Comunica la retención al responsable de custodia.');
        } catch {
          finish('Retención sin confirmar', 'No reabras el lote. Avisa de inmediato al responsable de custodia para suspender el acceso.');
        }
      });
      return;
    }
    const action = {
      quit: ['Guardar y salir', 'Se guardarán los cambios y se cerrará esta sesión.', 'Cambios guardados'],
      export: ['Terminar y exportar', 'Se exportará el lote completo y se cerrará la sesión.', 'Lote exportado']
    }[op];
    openDialog(action[0], [element('p', action[1])], action[0], () => withSave(async () => {
      if (op === 'export' && !batch.items.every(v => v.done)) throw new Error('Quedan imágenes sin cerrar.');
      const result = await api(op);
      if (!result.ok) throw new Error('No se pudo completar la operación.');
      finish(action[2], 'Sesión finalizada. Puedes cerrar esta pestaña.');
    }));
  }

  function editTool() {
    setTool('select');
    revealLayers(selected());
    if (selection.size) centerSelection();
    else toast('Selecciona una caja y arrastra el borde o el interior.');
  }

  function toggleBoxes() {
    hidden = !hidden;
    updateTool();
  }

  function layers(show) {
    $('layers').hidden = !show;
    $('viewOptions').setAttribute('aria-expanded', String(show));
  }

  function keyboard(e) {
    if (ended || locked || e.isComposing || $('dialog').open) return;
    const key = e.key.toLowerCase();
    const command = e.metaKey || e.ctrlKey;
    if (command && key === 's') {
      e.preventDefault();
      if (!e.repeat) saveNow();
      return;
    }
    if (e.target.closest('input,textarea,select,[contenteditable]')) {
      if (key === 'escape') {
        e.target.blur();
        layers(false);
      }
      return;
    }
    if (key === 'escape') {
      if (!$('layers').hidden) layers(false);
      else if (drag) cancelDrag();
      else if (tool !== 'select') setTool('select');
      else selectIds([]);
      return;
    }
    if (drag) return;
    if (command) {
      if (key === 'z') { e.preventDefault(); historyStep(!e.shiftKey); }
      return;
    }
    if (e.altKey) {
      const offset = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] }[key];
      const objects = selected().filter(visible);
      if (offset && objects.length) {
        e.preventDefault();
        const step = e.shiftKey ? 10 : 1;
        commitGeometry(moveBoxes(objects, step * offset[0], step * offset[1]));
      }
      return;
    }
    if (key === 'tab') {
      if (e.target === canvas || e.target === document.body || $('list').contains(e.target)) {
        if (visibleIds.length) { e.preventDefault(); cycle(e.shiftKey ? -1 : 1); }
      }
      return;
    }
    if (key === ' ') {
      if (!e.target.closest('button')) {
        e.preventDefault();
        space = true;
        updateTool();
      }
      return;
    }
    const commands = {
      '?': help, arrowleft: () => navigate(index - 1), arrowright: () => navigate(index + 1),
      a: () => changeStatus('accepted'), d: () => askReason('rejected'), q: () => askReason('doubt'),
      i: () => askReason('ignored'), r: () => askReason('rejected', true), u: () => changeStatus('restore'), b: duplicate,
      e: editTool, n: () => setTool('new'), h: toggleBoxes, c: centerSelection, f: fit,
      g: () => showZone(e.shiftKey ? -1 : 1)
    };
    if (Object.hasOwn(commands, key)) {
      e.preventDefault();
      if (!e.repeat) commands[key]();
    }
  }

  on('save', saveNow);
  on('retrySave', () => current?.error ? saveNow() : poll());
  on('retryLoad', async () => {
    loadFailed = false;
    if (item()?.state === 'error') {
      try {
        await api('retry', {i: index});
      } catch (error) {
        if (!ended) toast(error.message);
        return;
      }
    }
    if (item()?.state === 'ready') loadImage();
    else poll();
  });
  on('help', help);
  on('dismiss', () => $('dialog').close());
  on('cancel', () => $('dialog').close());
  $('dialog').addEventListener('close', () => {
    $('confirm').onclick = null;
    $('dialogBody').replaceChildren();
  });
  for (const op of ['hold', 'quit', 'export']) on(op, () => endSession(op));
  on('prev', () => navigate(index - 1));
  on('next', () => navigate(index + 1));
  $('photo').onchange = () => {
    navigate($('photo').selectedIndex);
    $('photo').blur();
  };
  on('objectsTab', () => setTab('objects'));
  on('imageTab', () => setTab('image'));
  on('collapse', () => togglePanel($('sidebar').hidden));
  on('review', reviewImage);
  for (const key of imageFields) {
    const input = $(key);
    input.addEventListener(key === 'note' ? 'input' : 'change', () => {
      edit(`Imagen: ${key}`, () => { current.row[key] = input.value; }, key === 'note' ? key : '');
    });
    input.onblur = () => { if (current) current.typing = ''; };
  }
  $('objectNote').oninput = () => {
    if (selection.size !== 1) return;
    const [o] = selected();
    edit('Nota de objeto', () => { o.note = $('objectNote').value; }, `nota-${o.id}`);
  };
  $('objectNote').onblur = () => { if (current) current.typing = ''; };
  for (const id of filters) $(id).onchange = () => {
    anchor = null;
    selectIds([]);
    renderList();
  };
  on('selectAll', () => { selectIds(visibleIds); revealLayers(selected()); });
  on('clear', () => selectIds([]));
  on('accept', () => changeStatus('accepted'));
  on('restore', () => changeStatus('restore'));
  on('reject', () => askReason('rejected'));
  on('ignore', () => askReason('ignored'));
  on('doubt', () => askReason('doubt'));
  on('other', () => askReason('rejected', true));
  on('changeReason', () => {
    const [o] = selected();
    if (o) askReason(o.status, o.category === 'other');
  });
  on('center', centerSelection);
  on('copy', duplicate);
  on('edit', editTool);
  on('undo', () => historyStep(true));
  on('redo', () => historyStep(false));
  on('minus', () => zoom(view.scale / 1.25));
  on('plus', () => zoom(view.scale * 1.25));
  on('zoom', () => zoom(1));
  on('fit', fit);
  on('zone', e => showZone(e.shiftKey ? -1 : 1));
  on('whole', fit);
  on('previousZone', () => showZone(-1));
  on('nextZone', () => showZone(1));
  on('hide', toggleBoxes);
  on('viewOptions', () => layers($('layers').hidden));
  on('fullscreen', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { toast('Pantalla completa no disponible.'); }
  });
  document.addEventListener('fullscreenchange', () => {
    $('fullscreen').setAttribute('aria-pressed', String(!!document.fullscreenElement));
    resize();
  });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('#layers,#viewOptions')) layers(false);
  });
  $('layers').oninput = () => {
    text('widthText', `${$('width').value} px`);
    draw();
  };
  for (const button of document.querySelectorAll('[data-tool]')) button.onclick = () => setTool(button.dataset.tool);
  canvas.addEventListener('pointerdown', pointerDown);
  canvas.addEventListener('pointermove', pointerMove);
  canvas.addEventListener('pointerup', pointerUp);
  canvas.addEventListener('pointercancel', cancelDrag);
  canvas.addEventListener('lostpointercapture', cancelDrag);
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    if (!canEdit()) return;
    const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? view.h : 1);
    zoom(view.scale * Math.exp(-dy * (e.ctrlKey ? .009 : .0025)), pointer(e));
  }, { passive: false });
  document.addEventListener('keydown', keyboard);
  document.addEventListener('keyup', e => {
    if (e.key === ' ' && space) { space = false; updateTool(); }
  });
  for (const event of ['pointermove', 'pointerdown', 'keydown', 'wheel']) {
    document.addEventListener(event, () => { lastActivity = performance.now(); }, { passive: true });
  }
  window.addEventListener('blur', () => {
    space = false;
    cancelDrag();
    updateTool();
  });
  window.addEventListener('focus', () => { lastActivity = lastTick = performance.now(); });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && !ended) flush().catch(() => {});
    lastTick = performance.now();
  });
  window.addEventListener('beforeunload', e => {
    if (!ended && current && current.seq !== current.saved) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  window.addEventListener('pagehide', () => finish('Sesión local cerrada', 'Abre el lanzador para volver.'));
  window.addEventListener('resize', resize);
  new ResizeObserver(resize).observe($('stage'));
  resize();
  if (!token) {
    finish('Falta el enlace de sesión', 'Abre el enlace completo que proporciona el servidor local.');
    return;
  }
  if (window.innerWidth <= 880) togglePanel(false);
  render();
  statusTimer = setInterval(poll, 3000);
  timeTimer = setInterval(renderTimes, 1000);
  poll();
})();
