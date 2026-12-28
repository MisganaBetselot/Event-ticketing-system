
// All calls use relative /api paths so they pass through the gateway.

export const session = {
  get: () => JSON.parse(localStorage.getItem('session') || 'null'),
  set: s => {
    s
      ? localStorage.setItem('session', JSON.stringify(s))
      : localStorage.removeItem('session')

    window.dispatchEvent(new Event('session'))
  }
}

function message(body, status) {
  const src = body?.error?.details || (body?.error ? null : body)

  const fields = src && typeof src === 'object'
    ? Object.entries(src).map(([k, v]) =>
        `${['detail', 'non_field_errors'].includes(k) ? '' : k.replace(/_/g, ' ') + ': '}${[].concat(v).join(' ')}`
      ).join(' ')
    : ''

  return fields || body?.error?.message ||
    `Request failed (${status}). Check that the service is running.`
}

async function refreshSession(s) {
  const r = await fetch('/api/users/refresh/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: s.refresh })
  })

  session.set(r.ok ? { ...s, ...(await r.json()) } : null)
  return r.ok
}

export async function api(path, {
  method = 'GET',
  body,
  headers = {},
  retry = true
} = {}) {
  const s = session.get()
  let res

  try {
    res = await fetch('/api' + path, {
      method,
      body: body && JSON.stringify(body),
      headers: {
        'Content-Type': 'application/json',
        ...(s && { Authorization: `Bearer ${s.access}` }),
        ...headers
      }
    })
  } catch {
    throw new Error('Cannot reach the server. Check your connection and try again.')
  }

  if (res.status === 401 && s && retry) {
    await refreshSession(s)
    return api(path, { method, body, headers, retry: false })
  }

  const json = await res.json().catch(() => null)

  if (!res.ok) {
    throw Object.assign(
      new Error(message(json, res.status)),
      { status: res.status }
    )
  }

  // Member 4's services wrap results in {success, data};
  // the others do not.
  const data = json && 'success' in json ? json.data : json

  return res.status === 202 ? { ...data, pending: true } : data
}

export async function downloadFile(path, filename, retry = true) {
  const s = session.get()

  let res

  try {
    res = await fetch('/api' + path, {
      method: 'GET',
      headers: {
        ...(s && { Authorization: `Bearer ${s.access}` })
      }
    })
  } catch {
    throw new Error('Cannot reach the server. Check your connection and try again.')
  }

  if (res.status === 401 && s && retry) {
    await refreshSession(s)
    return downloadFile(path, filename, false)
  }

  if (!res.ok) {
    const json = await res.json().catch(() => null)

    throw Object.assign(
      new Error(message(json, res.status)),
      { status: res.status }
    )
  }

  const blob = await res.blob()
  const url = URL.createObjectURL(blob)

  const link = document.createElement('a')
  link.href = url
  link.download = filename

  document.body.appendChild(link)
  link.click()
  link.remove()

  URL.revokeObjectURL(url)
}
