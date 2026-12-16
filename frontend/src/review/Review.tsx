import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { ArrowLeft, ClipboardCheck } from 'lucide-react'
import { ApiError, errorMessage } from '../api/client'
import type { ActionAlert, Alert, Client, ReviewInput } from '../api/client'
import { formatUtc, interval, Notice, PageHeader, REASONS, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export function needsReadBack(failure: unknown) {
  return !(failure instanceof ApiError) || failure.status === 408 || failure.status === 409 || failure.status >= 500
}

function isMissing(error: unknown) {
  return error instanceof ApiError && error.status === 404
}

export type Draft = ReviewInput & { verifying?: boolean }

export function ReviewForm<T extends Alert | ActionAlert>({ alert, client, onUpdate, onMissing, draft, edit }: {
  draft?: Draft
  edit?: (value?: Draft) => void
  alert: T
  client: {
    alert: (id: string, signal?: AbortSignal) => Promise<T>
    review: (id: string, body: ReviewInput, signal?: AbortSignal) => Promise<T>
  }
  onUpdate: (record: T, message: string) => void; onMissing: () => void
}) {
  const titleId = useId()
  const [decision, setDecision] = useState<ReviewInput['decision']>(draft?.decision ?? 'confirmed_observation')
  const [reason, setReason] = useState<ReviewInput['reason_code']>(draft?.reason_code ?? 'visible_example')
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [blocked, setBlocked] = useState(!!draft?.verifying)
  const [message, setMessage] = useState('')
  const request = useRef<AbortController | null>(null)
  const confirmButton = useRef<HTMLButtonElement>(null)
  const prepareButton = useRef<HTMLButtonElement>(null)

  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => { if (confirm) confirmButton.current?.focus() }, [confirm])

  function change(value: ReviewInput['decision'], code: ReviewInput['reason_code']) {
    setDecision(value)
    setReason(code)
    edit?.({ expected_revision: alert.revision, decision: value, reason_code: code })
  }

  async function send(readOnly = false) {
    if (request.current || (blocked && !readOnly)) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setMessage('')
    async function readBack() {
      try {
        const current = await client.alert(alert.alert_id, controller.signal)
        if (controller.signal.aborted) return
        setBlocked(false)
        if (edit && current.state === 'pending_review' && current.revision === alert.revision) {
          change(decision, reason)
          setMessage('Sigue pendiente. Comprueba el borrador y vuelve a preparar la decisión para reintentar.')
          return
        }
        onUpdate(current, edit && (current.state !== decision || current.review?.reason_code !== reason)
          ? 'El servicio registra otra decisión. No se sobrescribió ni se reenvió.'
          : 'Estado verificado en el backend. No se reenvió la decisión.')
      } catch (error) {
        if (controller.signal.aborted) return
        if (isMissing(error)) onMissing()
        else setMessage(errorMessage(error) + ' No se enviará otra decisión sin verificar.')
      }
    }
    try {
      if (readOnly) await readBack()
      else {
        edit?.({ expected_revision: alert.revision, decision, reason_code: reason, verifying: true })
        const updated = await client.review(alert.alert_id, {
          expected_revision: alert.revision, decision, reason_code: reason,
        }, controller.signal)
        if (!controller.signal.aborted) onUpdate(updated, 'Decisión guardada en el backend.')
      }
    } catch (error) {
      if (controller.signal.aborted) return
      if (isMissing(error)) onMissing()
      else if (needsReadBack(error)) {
        setBlocked(true)
        await readBack()
      } else {
        change(decision, reason)
        setMessage(errorMessage(error))
      }
    } finally {
      if (!controller.signal.aborted) {
        request.current = null
        setBusy(false)
        setConfirm(false)
      }
    }
  }

  return <section className="panel detail-panel" aria-labelledby={titleId}>
    <h2 id={titleId}><ClipboardCheck size={19} aria-hidden="true" /> Revisión manual</h2>
    <p className="muted">Decide sobre la observación sintética. La decisión queda registrada con tu credencial técnica.</p>
    {message && <Notice error>{message}</Notice>}
    <form onSubmit={event => {
      event.preventDefault()
      if (!confirm && !blocked && !busy) {
        change(decision, reason)
        setConfirm(true)
      }
    }}>
      <fieldset disabled={busy || confirm || blocked} className="form-fields">
        <label>Decisión<select value={decision} onChange={event => {
          const value = event.target.value as ReviewInput['decision']
          change(value, value === 'dismissed' ? 'insufficient_evidence' : 'visible_example')
        }}><option value="confirmed_observation">Confirmar observación</option><option value="dismissed">Descartar observación</option></select></label>
        <label>Motivo<select value={reason} onChange={event => change(decision, event.target.value as ReviewInput['reason_code'])}>
          {decision === 'confirmed_observation' ? <option value="visible_example">Ejemplo visible</option> :
            <><option value="insufficient_evidence">Evidencia insuficiente</option><option value="test_discard">Descarte de prueba</option></>}
        </select></label>
        <button ref={prepareButton} className="button primary" type="submit">Preparar decisión</button>
        {draft && <button type="button" className="button secondary" onClick={() => {
          setDecision('confirmed_observation')
          setReason('visible_example')
          edit?.()
          setMessage('')
        }}>Eliminar borrador</button>}
      </fieldset>
      {confirm && <div className="confirmation">
        <p><strong>Verifica la decisión</strong> · {decision === 'dismissed' ? 'Descartar' : 'Confirmar'} · {REASONS[reason]}</p>
        {busy && <p role="status">{blocked ? 'Verificando el estado sin reenviar…' : 'Esperando confirmación del servicio…'}</p>}
        <div className="actions">
          <button ref={confirmButton} className="button primary" type="button" disabled={busy || blocked}
            onKeyDown={event => {
              // Holding Enter on “Preparar” must not also submit after focus moves.
              if (event.repeat && (event.key === 'Enter' || event.key === ' ')) event.preventDefault()
            }}
            onClick={() => void send()}>{busy ? 'Comprobando…' : 'Enviar decisión'}</button>
          <button className="button secondary" type="button" disabled={busy} onClick={() => {
            setConfirm(false)
            requestAnimationFrame(() => prepareButton.current?.focus())
          }}>Cancelar</button>
        </div>
      </div>}
      {blocked && <>
        {!confirm && <p role="status">{busy ? 'Comprobando…' : 'Envío sin confirmar. Verifica antes de reintentar.'}</p>}
        <button className="button secondary" type="button" disabled={busy} onClick={() => void send(true)}>Verificar estado actual</button>
      </>}
    </form>
  </section>
}

export function AlertDetail({ client, id, mayReview, onMissing, back }: {
  client: Client; id: string; mayReview: boolean; onMissing: () => void; back: () => void
}) {
  const load = useCallback(async (signal: AbortSignal) => {
    try { return await client.alert(id, signal) }
    catch (error) {
      if (!signal.aborted && isMissing(error)) onMissing()
      throw error
    }
  }, [client, id, onMissing])
  const detail = useRemote(load)
  const [saved, setSaved] = useState<Alert>()
  const [message, setMessage] = useState('')
  const alert = saved ?? detail.data
  return <>
    <PageHeader label="Operaciones / Detalle" title="Detalle de alerta" description="Metadatos y revisión de una observación genérica."
      actions={<button className="button secondary" onClick={back}><ArrowLeft size={16} aria-hidden="true" /> Volver a la cola</button>} />
    {detail.error && <Notice error>{detail.error}</Notice>}
    {message && <Notice>{message}</Notice>}
    {!alert && detail.loading && <Notice>Cargando detalle…</Notice>}
    {!alert && detail.error && <Refresh loading={detail.loading} onClick={() => void detail.refresh()} />}
    {alert && <>
      <section className="panel detail-panel">
        <div className="detail-title"><h2>Observación genérica</h2><Status state={alert.state} /></div>
        <dl className="details">
          <div><dt>ID de alerta</dt><dd><code>{alert.alert_id}</code></dd></div>
          <div><dt>ID de evento</dt><dd><code>{alert.event_id}</code></dd></div>
          <div><dt>Fuente</dt><dd>{alert.source_id}</dd></div>
          <div><dt>Sesión</dt><dd>{alert.session_id}</dd></div>
          <div><dt>Escenario / secuencia</dt><dd>{alert.scenario_id ?? 'No declarada'} / {alert.scenario_sequence ?? '—'}</dd></div>
          <div><dt>Intervalo relativo a la sesión</dt><dd className="mono">{interval(alert.start_ns, alert.end_ns)}</dd></div>
          <div><dt>Admisión</dt><dd>{formatUtc(alert.admitted_at_ns)}</dd></div>
          <div><dt>Incertidumbre</dt><dd>{alert.uncertainty === 'none_known' ? 'Ninguna declarada' : 'Incertidumbre sintética declarada'}</dd></div>
          <div><dt>Revisión</dt><dd>{alert.revision}{alert.review && ` · ${REASONS[alert.review.reason_code]} · ${formatUtc(alert.review.reviewed_at_ns)}`}</dd></div>
        </dl>
      </section>
      {mayReview && alert.state === 'pending_review' &&
        <ReviewForm alert={alert} client={client} onMissing={onMissing} onUpdate={(record, text) => { setSaved(record); setMessage(text) }} />}
    </>}
  </>
}
