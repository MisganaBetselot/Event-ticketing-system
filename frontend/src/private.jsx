import { useEffect, useRef, useState } from 'react'
import { Html5Qrcode } from 'html5-qrcode'
import { api, session } from './api'
import { useApi, useForm, State, Note, Field, when, money } from './ui'

export function MyTickets() {
  const q = useApi('/tickets/my/')
  return <><h1>My tickets</h1><State q={q}>{list => list.length ? <div className="list">{list.map(t =>
    <article className={'ticket ' + t.status} key={t.id}>
      <div className="side"><img src={t.qr_code} alt={`QR code for ${t.event_title}`} /></div>
      <div className="main"><h3>{t.event_title}</h3><p>{t.ticket_type}</p>
        <span className="badge">{t.status}</span>{t.used_at && <p className="muted">Used {when(t.used_at)}</p>}
        <details><summary>Show ticket code</summary><code>{t.qr_token}</code></details><button className="ghost" onClick={() => window.print()}>Print or save as PDF</button></div></article>)}</div>
    : <p className="muted">You have no tickets yet. Browse events to buy one.</p>}</State></>
}


function Report() {
  const q = useApi('/reports/summary/')
  const [exporting, setExporting] = useState('')
  const [exportError, setExportError] = useState('')

  const exportReport = async (format) => {
    setExporting(format)
    setExportError('')

    try {
      const { downloadFile } = await import('./api')

      const filename = format === 'pdf'
        ? 'sales-attendance-report.pdf'
        : 'sales-attendance-report.xlsx'

      await downloadFile(
        `/reports/export/${format}/`,
        filename
      )
    } catch (error) {
      setExportError(error.message)
    } finally {
      setExporting('')
    }
  }

  return <section>
    <h2>
      Sales and attendance{' '}
      <button className="ghost" onClick={q.reload}>
        Refresh
      </button>
    </h2>

    <div className="actions">
      <button
        className="ghost"
        disabled={!!exporting}
        onClick={() => exportReport('pdf')}
      >
        {exporting === 'pdf' ? 'Preparing PDF...' : 'Export PDF'}
      </button>

      <button
        className="ghost"
        disabled={!!exporting}
        onClick={() => exportReport('excel')}
      >
        {exporting === 'excel' ? 'Preparing Excel...' : 'Export Excel'}
      </button>
    </div>

    {exportError && (
      <p className="note error" role="alert">{exportError}</p>
    )}

    <State q={q}>
      {r => <>
        <div className="stats">
          {[
            ['Tickets sold', r.tickets_sold],
            ['Revenue', money(r.total_revenue)],
            ['Checked in', r.attendance],
            ['Remaining', r.remaining_quantity]
          ].map(([k, v]) =>
            <div key={k}><b>{v}</b>{k}</div>
          )}
        </div>

        {r.by_ticket_type.length > 0 &&
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    'Event',
                    'Type',
                    'Sold',
                    'Revenue',
                    'Checked in',
                    'Left'
                  ].map(h => <th key={h}>{h}</th>)}
                </tr>
              </thead>

              <tbody>
                {r.by_ticket_type.map(x =>
                  <tr key={x.ticket_type_id}>
                    <td>{x.event_title}</td>
                    <td>{x.ticket_type}</td>
                    <td>{x.tickets_sold}</td>
                    <td>{money(x.revenue)}</td>
                    <td>{x.attendance}</td>
                    <td>{x.remaining}</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        }
      </>}
    </State>
  </section>
}


function EventFields({ e = {} }) {
  const local = d => d ? new Date(new Date(d) - new Date(d).getTimezoneOffset() * 6e4).toISOString().slice(0, 16) : ''
  return <><Field label="Title"><input name="title" required maxLength="200" defaultValue={e.title} /></Field>
    <Field label="Location"><input name="location" required maxLength="200" defaultValue={e.location} /></Field>
    <Field label="Starts"><input name="start_date" type="datetime-local" required defaultValue={local(e.start_date)} /></Field>
    <Field label="Ends"><input name="end_date" type="datetime-local" required defaultValue={local(e.end_date)} /></Field>
    <Field label="Description"><textarea name="description" rows="3" defaultValue={e.description} /></Field></>
}
// Only send dates the user changed: the API rejects a start date in the past.
const toBody = (f, form) => Object.fromEntries(Object.entries(f).flatMap(([k, v]) =>
  !k.endsWith('_date') ? [[k, v]] : v !== form.elements[k].defaultValue || !form.dataset.edit ? [[k, new Date(v).toISOString()]] : []))

function TypeRow({ e, t, reload }) {
  const url = `/events/${e.id}/ticket-types/${t.id}/`
  const save = useForm(async f => { await api(url, { method: 'PATCH', body: f }); reload() })
  const remove = useForm(async () => { if (confirm(`Delete "${t.name}"?`)) { await api(url, { method: 'DELETE' }); reload() } })
  return <details><summary>{t.name}: {money(t.price)}, {t.available_quantity} seats</summary>
    <form onSubmit={save.onSubmit}><Field label="Name"><input name="name" required defaultValue={t.name} /></Field>
      <Field label="Price (ETB)"><input name="price" type="number" min="0" step="0.01" required defaultValue={t.price} /></Field>
      <Field label="Seats"><input name="available_quantity" type="number" min="0" required defaultValue={t.available_quantity} /></Field>
      <Note>{save.error}</Note><button disabled={save.busy}>Save ticket type</button></form>
    <form onSubmit={remove.onSubmit}><Note>{remove.error}</Note><button className="ghost" disabled={remove.busy}>Delete ticket type</button></form></details>
}

function Manage({ e, reload }) {
  const edit = useForm(async (f, form) => { await api(`/events/${e.id}/`, { method: 'PATCH', body: toBody(f, form) }); reload() })
  const add = useForm(async (f, form) => { await api(`/events/${e.id}/ticket-types/`, { method: 'POST', body: f }); form.reset(); reload() })
  const status = useForm(async () => {
    const cancel = e.status === 'published'
    if (cancel && !confirm(`Cancel "${e.title}"?`)) return
    await api(`/events/${e.id}/`, cancel ? { method: 'DELETE' } : { method: 'PATCH', body: { status: 'published' } }); reload()
  })
  return <article className="card"><h3>{e.title} <span className="badge">{e.status}</span></h3>
    <p className="muted">{e.location}, {when(e.start_date)}</p>
    {e.ticket_types.map(t => <TypeRow key={t.id} e={e} t={t} reload={reload} />)}
    <details><summary>Add ticket type</summary><form onSubmit={add.onSubmit}>
      <Field label="Name"><input name="name" required /></Field><Field label="Price (ETB)"><input name="price" type="number" min="0" step="0.01" required /></Field>
      <Field label="Seats"><input name="available_quantity" type="number" min="0" required /></Field><Note>{add.error}</Note><button disabled={add.busy}>Add ticket type</button></form></details>
    <details><summary>Edit event</summary><form data-edit="1" onSubmit={edit.onSubmit}><EventFields e={e} /><Note>{edit.error}</Note><button disabled={edit.busy}>Save changes</button></form></details>
    <form onSubmit={status.onSubmit}><Note>{status.error}</Note><button className="ghost" disabled={status.busy}>{e.status === 'published' ? 'Cancel event' : 'Publish event'}</button></form></article>
}

export function Dashboard() {
  const q = useApi('/events/?mine=1')
  const create = useForm(async (f, form) => { await api('/events/', { method: 'POST', body: toBody(f, form) }); form.reset(); q.reload() })
  return <><h1>Organizer dashboard</h1><Report />
    <details className="card"><summary>Create an event</summary><form onSubmit={create.onSubmit}><EventFields /><Note>{create.error}</Note><button disabled={create.busy}>Create draft</button></form></details>
    <h2>My events</h2><State q={q}>{list => list.length ? <div className="grid">{list.map(e => <Manage key={e.id} e={e} reload={q.reload} />)}</div> : <p className="muted">No events yet. Create your first one above.</p>}</State></>
}

export function Scan() {
  const events = useApi('/events/'), [eventId, setEventId] = useState(''), [result, setResult] = useState(), [camera, setCamera] = useState(false), [camError, setCamError] = useState('')
  const busy = useRef(false), last = useRef(''), send = useRef()
  send.current = async token => {
    if (busy.current) return
    busy.current = true; setResult({ type: 'info', text: 'Checking…' })
    try {
      const d = await api('/checkin/scan/', { method: 'POST', body: { qr_token: token, ...(eventId && { event_id: eventId }) } })
      setResult({ type: 'success', text: `Admit: ${d.event_title}, ${d.ticket_type}` })
    } catch (x) { setResult({ type: 'error', text: `Do not admit. ${x.message}` }); if (x.status >= 500 || !x.status) last.current = '' }
    busy.current = false
  }
  useEffect(() => {
    if (!camera) return
    const reader = new Html5Qrcode('reader'); last.current = ''
    const started = reader.start({ facingMode: 'environment' }, { fps: 8, qrbox: 220 }, t => { if (t !== last.current) { last.current = t; send.current(t) } })
    started.catch(() => { setCamError('Camera unavailable. Allow camera access, use localhost or HTTPS, or type the code.'); setCamera(false) })
    return () => { started.then(() => reader.stop()).catch(() => {}) }
  }, [camera])
  const manual = useForm(async (f, form) => { await send.current(f.token.trim()); form.reset() })
  return <div className="narrow"><h1>Gate scanning</h1>
    <Field label="Event at this gate"><select value={eventId} onChange={e => setEventId(e.target.value)}><option value="">Any event</option>{events.data?.map(e => <option key={e.id} value={e.id}>{e.title}</option>)}</select></Field>
    <button onClick={() => { setCamError(''); setCamera(!camera) }}>{camera ? 'Stop camera' : 'Start camera'}</button>
    <Note>{camError}</Note><div id="reader" />
    {result && <p className={'note big ' + result.type} role="alert">{result.text}</p>}
    <form onSubmit={manual.onSubmit}><Field label="Or type the ticket code"><input name="token" required maxLength="64" /></Field><button className="ghost">Check in</button></form></div>
}
