"""Local, read-only view for one verified visual review page.

Return the HTML in memory. The host must authorize the reviewer, keep the
response private, and not store/cache it without an explicit retention grant.
No external assets, media, requests, identity, inference or write operations.
This is a candidate screen, not an installed Studio route.
"""

from collections.abc import Callable
import base64
import hashlib
import json
import sqlite3
from typing import Any

from tools.visual_review import _gate, review_page

_TEMPLATE = r"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-__SCRIPT__'; style-src 'sha256-__STYLE__'; base-uri 'none'; form-action 'none'">
<title>Sanvic · Revisión de observaciones</title>
<style>
:root{color-scheme:light dark;font:15px/1.5 system-ui,sans-serif;--bg:#f4f6f7;--panel:#fff;--line:#cbd2d8;--text:#19272f;--muted:#4b606c;--accent:#17644b}
@media(prefers-color-scheme:dark){:root{--bg:#12181c;--panel:#1b252c;--line:#46565f;--text:#e5edf1;--muted:#b0c1cb;--accent:#70d1a9}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text)}main{max-width:1080px;margin:auto;padding:20px}h1{font-size:1.55rem;margin:0}h2{font-size:1.05rem;margin:.5rem 0}p{margin:.5rem 0}.muted{color:var(--muted)}.panel{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px;margin:12px 0}.layout{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:12px}.layout>.panel{margin:0}.toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}button{font:inherit;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:5px;padding:7px 12px;cursor:pointer}button:disabled{opacity:.5;cursor:default}button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:3px}input[type=range]{width:100%;accent-color:var(--accent)}svg{display:block;width:100%;max-height:440px;background:var(--bg);border:1px solid var(--line)}dl{display:grid;grid-template-columns:1fr 1.2fr;gap:7px 12px;margin:12px 0}dt{color:var(--muted)}dd{margin:0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{text-align:left;padding:7px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted)}.scroll{overflow-x:auto}.strong{font-weight:650}.note{border-left:3px solid var(--accent);padding-left:12px}@media(max-width:700px){main{padding:12px}.layout{grid-template-columns:1fr}}
</style></head>
<body><main>
<h1>Revisión de observaciones</h1><p class="muted">Sanvic · Archivo verificado · Lectura local</p>
<section class="panel note" aria-label="Límites de la evidencia"><strong>Resultado físico: abstención.</strong><p>Esta vista contiene propuestas visuales y regiones nominales. No muestra el vídeo original ni acredita contacto, continuidad física o un evento.</p><p id="context" class="muted"></p></section>
<section class="panel" aria-label="Navegación"><div class="toolbar"><button id="prev">Anterior</button><button id="next">Siguiente</button><span id="position" class="strong" aria-live="polite"></span></div><label for="seek">Posición en esta página</label><input id="seek" type="range" min="0" value="0" step="1"></section>
<div class="layout"><section class="panel"><h2>Rejilla de propuestas</h2><p class="muted">Representación geométrica, sin imagen de fondo.</p><svg id="grid" role="img" aria-label="Propuestas de botella en la rejilla del detector" xmlns="http://www.w3.org/2000/svg"></svg><p id="proposal-note" class="muted"></p></section>
<section class="panel"><h2>Observación seleccionada</h2><dl><dt>PTS nativo</dt><dd id="pts"></dd><dt>Tiempo relativo (ns)</dt><dd id="ns"></dd><dt>Detector</dt><dd id="status"></dd><dt>Propuestas Bottle 39</dt><dd id="count"></dd><dt>Seguimiento base</dt><dd id="base"></dd><dt>Seguimiento híbrido</dt><dd id="hybrid"></dd></dl><h2>Decisiones visuales del clip</h2><p id="decision-base"></p><p id="decision-hybrid"></p></section></div>
<section class="panel"><h2>Tramos de soporte híbrido</h2><p class="muted">Se conserva el cierre original. Un tramo de soporte no certifica presencia entre muestras.</p><div class="scroll"><table><thead><tr><th>Segmento</th><th>Primera / última observación</th><th>Confirmación del cierre</th><th>Motivo</th></tr></thead><tbody id="spans"></tbody></table></div></section>
</main><script id="review-data" type="application/json">__SANVIC_DATA__</script>
<script>
'use strict';
const data=JSON.parse(document.getElementById('review-data').textContent);
const $=id=>document.getElementById(id); const txt=(id,value)=>{$(id).textContent=String(value)};
const status={omitted:'Omitida: no hubo llamada',empty:'Llamada sin detecciones',no_bottle_proposed:'Sin propuesta de botella (otras detecciones)',bottle_proposed:'Propuesta de botella (no verificada)'};
const outcomes={crossing:'Cambio de lado visual condicionado',no_crossing:'Mismo lado visual observado',abstain:'Abstención visual'};
const reason={eof:'Fin de medio',gap:'Hueco temporal',lost:'Pérdida de soporte',new_segment:'Nuevo segmento'};
const svg=$('grid');svg.setAttribute('viewBox',`0 0 ${data.grid.width} ${data.grid.height}`);
const slider=$('seek');slider.max=String(data.frames.length-1);
const interval=s=>s.segment===null?'Sin observación':`Segmento ${s.segment} · [${s.nominal_interval_mm[0]}, ${s.nominal_interval_mm[1]}] mm nominales`;
const decision=d=>`${outcomes[d.outcome]||d.outcome} · ${d.observed}/${d.samples} observaciones · ambiguas: ${d.ambiguous}`;
txt('context',`Cuadros ${data.start+1}–${data.stop} de ${data.total_frames} · ${data.detector_calls} llamadas en el clip · reloj 1/${data.ticks_per_second} s`);
txt('decision-base','Base: '+decision(data.decisions.baseline));txt('decision-hybrid','Híbrido: '+decision(data.decisions.hybrid));
function show(i){const r=data.frames[i];if(!r)return;slider.value=String(i);$('prev').disabled=i===0;$('next').disabled=i===data.frames.length-1;txt('position',`Cuadro ${r.index+1} de ${data.total_frames}`);txt('pts',r.pts);txt('ns',r.ns);txt('status',status[r.detector_status]||'Estado desconocido');txt('count',r.bottle_proposals.length);txt('base',interval(r.baseline));txt('hybrid',interval(r.hybrid));svg.replaceChildren();let visible=0;for(const p of r.bottle_proposals){const [x0,y0,x1,y1]=p.box_xyxy;const left=Math.max(0,x0),top=Math.max(0,y0),right=Math.min(data.grid.width,x1),bottom=Math.min(data.grid.height,y1);if(right<=left||bottom<=top)continue;const box=document.createElementNS(svg.namespaceURI,'rect');for(const [k,v] of Object.entries({x:left,y:top,width:right-left,height:bottom-top,fill:'none',stroke:'#13885f','stroke-width':3,'vector-effect':'non-scaling-stroke'}))box.setAttribute(k,String(v));const title=document.createElementNS(svg.namespaceURI,'title');title.textContent='Propuesta · puntuación original '+String(p.score);box.append(title);svg.append(box);visible++}txt('proposal-note',visible?`Cajas visibles: ${visible}. La puntuación del detector no es una probabilidad calibrada.`:'No hay caja de botella visible en esta observación. No equivale a ausencia real.');}
$('prev').addEventListener('click',()=>show(Number(slider.value)-1));$('next').addEventListener('click',()=>show(Number(slider.value)+1));slider.addEventListener('input',()=>show(Number(slider.value)));
for(const s of data.hybrid_support){const tr=document.createElement('tr');for(const v of [s.segment,`${s.first+1} / ${s.last+1}`,s.closed_at===null?'Sin cuadro posterior (EOF)':s.closed_at+1,reason[s.reason]||s.reason]){const td=document.createElement('td');td.textContent=String(v);tr.append(td)}$('spans').append(tr)}if(!data.hybrid_support.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=4;td.textContent='No hay tramos de soporte que intersecten esta página.';tr.append(td);$('spans').append(tr)}show(0);
</script></body></html>"""


def _pin_assets(template: str) -> str:
    """Only allow the two static, local assets, never payload-provided code."""
    for tag in ("script", "style"):
        asset = template.split(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]
        digest = base64.b64encode(hashlib.sha256(asset.encode()).digest()).decode()
        template = template.replace(f"__{tag.upper()}__", digest, 1)
    return template


_PINNED = _pin_assets(_TEMPLATE)


def review_html(
    db: sqlite3.Connection,
    profile: Any,
    witness: Any,
    *,
    permitted: Callable[[], bool],
    start: int = 0,
    count: int = 64,
) -> str:
    """Render a bounded page in memory; no browser or network is started."""
    page = review_page(
        db, profile, witness, permitted=permitted, start=start, count=count
    )
    # Escape script delimiters even though the page is already verified. Data
    # is never interpolated into markup or passed to innerHTML in the browser.
    raw = json.dumps(page, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    raw = raw.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    html = _PINNED.replace("__SANVIC_DATA__", raw, 1)
    _gate(permitted)
    return html
