import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
export function useApi(path) {
  const [state, set] = useState({ loading: true })
  const load = useCallback(() => {
    set(s => ({ ...s, loading: true, error: null }))
    api(path).then(data => set({ data })).catch(e => set({ error: e.message }))
  }, [path])
  useEffect(load, [load])
  return { ...state, reload: load }
}
export const Note = ({ type = 'error', children }) => children ? <p className={'note ' + type} role="status">{children}</p> : null
export const State = ({ q, children }) => q.data ? children(q.data)
  : q.error ? <div><Note>{q.error}</Note><button onClick={q.reload}>Try again</button></div>
  : <p className="muted">Loading…</p>
export const when = d => new Date(d).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })
export const money = n => `${Number(n).toLocaleString('en', { minimumFractionDigits: 2 })} ETB`
export const Field = ({ label, children }) => <label>{label}{children}</label>
// Turns a submit event into a plain object and tracks busy and error states.
export function useForm(action) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const onSubmit = async e => {
    e.preventDefault()
    const form = e.target
    setBusy(true); setError('')
    try { await action(Object.fromEntries(new FormData(form)), form) } catch (x) { setError(x.message) }
    setBusy(false)
  }
  return { busy, error, onSubmit }
}

const eye = 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z'
export function Password({ label, ...props }) {
  const [show, setShow] = useState(false)
  return <Field label={label}><span className="pw"><input type={show ? 'text' : 'password'} required {...props} />
    <button type="button" aria-label={show ? 'Hide password' : 'Show password'} aria-pressed={show} onClick={() => setShow(!show)}>
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8"><path d={eye} />{show && <path d="M4 4l16 16" />}</svg>
    </button></span></Field>
}
