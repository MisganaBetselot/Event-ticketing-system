import { useRef, useState } from 'react'
import { Link, useNavigate, useParams, useLocation } from 'react-router-dom'
import { api, session } from './api'
import { useApi, useForm, State, Note, Field, when, money, Password } from './ui'

export function Events() {
  const q = useApi('/events/'), [term, setTerm] = useState(''), [sort, setSort] = useState('date')
  return <>
    <header className="hero"><h1>What is happening in town</h1><p>Concerts, talks and gatherings. Get your ticket online and walk in with a QR code.</p>
      <input aria-label="Search events" placeholder="Search by title or place" value={term} onChange={e => setTerm(e.target.value)} /></header>
    <div className="bar"><h2>Upcoming events</h2><select aria-label="Sort events" value={sort} onChange={e => setSort(e.target.value)}><option value="date">Soonest first</option><option value="price">Lowest price first</option></select></div>
    <State q={q}>{events => {
      const list = events.filter(e => (e.title + e.location).toLowerCase().includes(term.toLowerCase()))
      const low = e => Math.min(...e.ticket_types.map(t => +t.price), 1e12)
      list.sort((a, b) => sort === 'price' ? low(a) - low(b) : new Date(a.start_date) - new Date(b.start_date))
      return list.length ? <div className="list">{list.map(e => {
        const d = new Date(e.start_date), prices = e.ticket_types.map(t => +t.price)
        return <Link className="stub" key={e.id} to={`/events/${e.id}`}>
          <div className="side"><b>{d.getDate()}</b>{d.toLocaleString('en', { month: 'short' })}</div>
          <div className="main"><h3>{e.title}</h3><p className="muted">{e.location}, {when(e.start_date)}</p>
            <strong>{prices.length ? `From ${money(Math.min(...prices))}` : 'Tickets coming soon'}</strong></div></Link>
      })}</div> : <p className="muted">No events match. Try another search or check back later.</p>
    }}</State></>
}

const newKey = () => Date.now().toString(36) + Math.random().toString(36).slice(2)

function Checkout({ event }) {
  const [type, setType] = useState(event.ticket_types[0]?.id), [qty, setQty] = useState(1)
  const [done, setDone] = useState(''), key = useRef(newKey()), nav = useNavigate(), user = session.get()?.user
  const chosen = event.ticket_types.find(t => t.id === type)
  const form = useForm(async f => {
    try {
      const order = await api('/tickets/purchase/', { method: 'POST', headers: { 'Idempotency-Key': key.current },
        body: { event_id: event.id, ticket_type_id: type, quantity: qty, payment_method: f.payment_method, simulate: f.simulate } })
      if (order.pending) return setDone('Payment is still pending. Check My tickets in a few minutes before buying again.')
      nav('/tickets')
    } catch (x) { if (x.status === 402) key.current = newKey(); throw x }
  })
  const change = fn => v => { key.current = newKey(); setDone(''); fn(v) }
  if (event.status !== 'published') return <Note>This event is not on sale.</Note>
  if (!chosen) return <p className="muted">Tickets are not on sale yet.</p>
  if (!user) return <Link className="button" to="/login" state={{ from: `/events/${event.id}` }}>Log in to buy tickets</Link>
  if (user.role !== 'attendee') return <p className="muted">Only attendee accounts can buy tickets.</p>
  return <form className="card" onSubmit={form.onSubmit}><h2>Buy tickets</h2>
    <Field label="Ticket type"><select value={type} onChange={e => change(setType)(e.target.value)}>
      {event.ticket_types.map(t => <option key={t.id} value={t.id}>{t.name}, {money(t.price)}</option>)}</select></Field>
    <Field label="Tickets (up to 10)"><span className="step"><button type="button" aria-label="Fewer" disabled={qty <= 1} onClick={() => change(setQty)(qty - 1)}>−</button><output>{qty}</output><button type="button" aria-label="More" disabled={qty >= 10} onClick={() => change(setQty)(qty + 1)}>+</button></span></Field>
    <Field label="Payment method"><select name="payment_method" onChange={() => change(() => {})()}><option value="mock_card">Card (sandbox)</option><option value="mock_mobile">Mobile money (sandbox)</option></select></Field>
    <details><summary>Sandbox testing</summary><Field label="Payment result"><select name="simulate" onChange={() => change(() => {})()}><option value="success">Succeed</option><option value="failure">Decline</option></select></Field></details>
    <p className="total">Total <b>{money(chosen.price * qty)}</b></p>
    <Note>{form.error}</Note><Note type="success">{done}</Note>
    <button disabled={form.busy || !!done}>{form.busy ? 'Processing…' : 'Pay and get tickets'}</button></form>
}

export function EventDetail() {
  const q = useApi(`/events/${useParams().id}/`)
  return <State q={q}>{e => <div className="split"><article><h1>{e.title}</h1>
    <p><b>{e.location}</b><br />{when(e.start_date)} to {when(e.end_date)}</p><p className="pre">{e.description}</p></article>
    <Checkout event={e} /></div>}</State>
}

export function Auth({ register }) {
  const nav = useNavigate(), from = useLocation().state?.from
  const form = useForm(async f => {
    if (register && f.password !== f.confirm) throw new Error('The two passwords do not match.')
    delete f.confirm
    if (register) await api('/users/register/', { method: 'POST', body: f })
    const s = await api('/users/login/', { method: 'POST', body: { username: f.username, password: f.password }, retry: false })
    session.set(s)
    nav(from || { organizer: '/dashboard', admin: '/dashboard', gate_staff: '/scan' }[s.user.role] || '/')
  })
  return <form className="card narrow" onSubmit={form.onSubmit} key={String(!!register)}>
    <h1>{register ? 'Create account' : 'Log in'}</h1>
    <Field label="Username"><input name="username" required autoComplete="username" /></Field>
    {register && <><Field label="Email"><input name="email" type="email" required /></Field>
      <Field label="I want to"><select name="role"><option value="attendee">Attend events</option><option value="organizer">Organize events</option></select></Field></>}
    <Password label="Password" name="password" autoComplete={register ? 'new-password' : 'current-password'} />
    {register && <><small className="muted">At least 8 characters. Avoid common words and all numbers.</small><Password label="Confirm password" name="confirm" autoComplete="new-password" /></>}
    <Note>{form.error}</Note>
    <button disabled={form.busy}>{form.busy ? 'Please wait…' : register ? 'Create account' : 'Log in'}</button>
    <Link to={register ? '/login' : '/register'} state={{ from }}>{register ? 'I already have an account' : 'Create a new account'}</Link></form>
}
