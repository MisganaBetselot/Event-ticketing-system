import { Link } from 'react-router-dom'

export const About = () => <div className="page">
  <div className="photo about" role="img" aria-label="People at an event" />
  <h1>About AradaEvent</h1>
  <p>AradaEvent is a simple way to publish events, sell tickets and let people in at the door. Organizers see sales and attendance in one place. Guests keep their tickets on their phone.</p>
  <h2>For guests</h2><p>Find an event, choose your ticket and show the QR code at the gate.</p>
  <h2>For organizers</h2><p>Create a draft, add ticket types, then publish when you are ready. Capacity is enforced, so you do not oversell.</p>
  <h2>At the gate</h2><p>Staff scan with a phone or laptop camera. Each ticket admits one person, once.</p>
  <Link className="button" to="/register">Create an account</Link></div>

const faq = [
  ['How do I get my ticket?', 'After payment it appears under My tickets with its own QR code.'],
  ['Is the payment real?', 'No. This version uses a sandbox payment, so no money is taken.'],
  ['The camera does not start', 'Allow camera access and open the site on localhost or over HTTPS. You can also type the ticket code.'],
  ['Can a ticket be used twice?', 'No. A second scan is refused.'],
  ['How do I sell tickets?', 'Sign up as an organizer, then open the Dashboard.']]
export const Help = () => <div className="page"><h1>Help</h1>{faq.map(([q, a]) => <details className="card" key={q}><summary>{q}</summary><p>{a}</p></details>)}</div>
