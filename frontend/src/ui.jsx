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
