import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, NavLink, Link, Navigate, useLocation } from 'react-router-dom'
import { session } from './api'
import { Events, EventDetail, Auth } from './public'
import { MyTickets, Dashboard, Scan } from './private'
import './styles.css'

function Guard({ user, roles, children }) {
  const from = useLocation().pathname
  if (!user) return <Navigate to="/login" state={{ from }} replace />
  return roles.includes(user.role) ? children : <p>Your account does not have access to this page.</p>
}
function App() {
  const [s, set] = useState(session.get)
  useEffect(() => { const f = () => set(session.get()); addEventListener('session', f); return () => removeEventListener('session', f) }, [])
  const user = s?.user, is = (...r) => r.includes(user?.role)
  return <BrowserRouter>
    <nav><Link className="brand" to="/">Gatepass</Link><NavLink to="/" end>Events</NavLink>
      {is('attendee') && <NavLink to="/tickets">My tickets</NavLink>}
      {is('organizer', 'admin') && <NavLink to="/dashboard">Dashboard</NavLink>}
      {is('gate_staff', 'admin') && <NavLink to="/scan">Scan</NavLink>}
      <span className="spacer" />
      {user ? <><span>{user.username}</span><button className="ghost" onClick={() => session.set(null)}>Log out</button></>
        : <><NavLink to="/login">Log in</NavLink><NavLink to="/register">Sign up</NavLink></>}</nav>
    <main key={user?.id || 'guest'}><Routes>
      <Route path="/" element={<Events />} /><Route path="/events/:id" element={<EventDetail />} />
      <Route path="/login" element={<Auth />} /><Route path="/register" element={<Auth register />} />
      <Route path="/tickets" element={<Guard user={user} roles={['attendee']}><MyTickets /></Guard>} />
      <Route path="/dashboard" element={<Guard user={user} roles={['organizer', 'admin']}><Dashboard /></Guard>} />
      <Route path="/scan" element={<Guard user={user} roles={['gate_staff', 'admin']}><Scan /></Guard>} />
      <Route path="*" element={<p>Page not found. <Link to="/">Back to events</Link></p>} />
    </Routes></main></BrowserRouter>
}
createRoot(document.getElementById('root')).render(<App />)
