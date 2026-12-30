const states = {
  contact: 'Compatible con apoyo', airborne: 'Compatible con separación',
  intermediate: 'Estado intermedio', unknown: 'Sin determinar',
}
const causes = {
  supported: 'Apoyo indicado por el testigo', separated: 'Separación indicada por el testigo',
  unknown_support: 'Apoyo desconocido', below_separation: 'Separación insuficiente',
  unverified_geometry: 'Geometría sin verificar', missing_bounds: 'Sin cotas',
  negative_gap: 'Intervalo negativo', wide_bounds: 'Cotas demasiado amplias',
  conflicting_support: 'Apoyo incompatible con las cotas', missing_witness: 'Falta el testigo externo',
  ambiguous: 'Asociación ambigua', missing_frame: 'Falta el cuadro', no_recovery: 'Sin recuperación',
  detector_disagreement: 'Desacuerdo con el detector', unseeded: 'Seguimiento sin inicializar',
  no_bottle: 'Sin propuesta de botella', multiple_bottles: 'Varias botellas propuestas',
  border_or_size: 'Borde o tamaño no válido', weak_features: 'Pocos puntos de referencia',
  forward_unavailable: 'Flujo hacia delante no disponible', backward_unavailable: 'Flujo inverso no disponible',
  insufficient_flow: 'Flujo insuficiente', inconsistent_flow: 'Flujo incoherente',
  scale_jump: 'Salto de escala', flow_border: 'Flujo fuera de margen',
  appearance_changed: 'Cambio de apariencia', tracking_lost: 'Seguimiento perdido',
}
const cuts = {
  clock_gap: 'Salto de reloj', reacquired: 'Recuperación sin continuidad',
  segment_start: 'Nuevo segmento', tracking_break: 'Seguimiento interrumpido',
  unverified_continuity: 'Continuidad sin verificar',
}
export type Contact = {
  first: number; last: number; state: keyof typeof states; reason: keyof typeof causes
  cut: keyof typeof cuts | null
  candidate?: { action: 'lift' | 'deposit'; old: number; new: number; confirmed: number }
}

export function ContactReview({ detail, inspect }: { detail: Contact; inspect: (at: number) => void }) {
  const event = detail.candidate
  return <section aria-label="Hipótesis de contacto" aria-live="polite">
    <strong>Contacto experimental · cuadros {detail.first+1}–{detail.last+1}</strong>
    <p>{states[detail.state]} · {causes[detail.reason]}</p>
    {detail.cut && <p>{cuts[detail.cut]}</p>}
    {event && <p>Posible {event.action === 'lift' ? 'levantamiento' : 'depósito'} entre los cuadros {event.old+1} y {event.new+1}.
      {' '}Candidato disponible en el cuadro {event.confirmed+1}.</p>}
    {event && <div className="sv-seek">
      <button onClick={() => inspect(event.old)}>Estado anterior · {event.old+1}</button>
      <button onClick={() => inspect(event.new)}>Primer cambio · {event.new+1}</button>
    </div>}
    <p>Diagnóstico de laboratorio. No acredita una acción física.</p>
  </section>
}
