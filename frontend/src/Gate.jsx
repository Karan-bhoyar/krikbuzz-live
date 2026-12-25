import { useEffect, useState } from 'react'
import App from './App'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const KEY = 'krikbuzz_session'
const loggedIn = () => Boolean(localStorage.getItem(KEY))

export default function Gate() {
  const [inside, setInside] = useState(loggedIn)
  const [signup, setSignup] = useState(false)
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // Sign out or an expired token brings the login screen back.
  useEffect(() => {
    const timer = setInterval(() => setInside(loggedIn()), 500)
    return () => clearInterval(timer)
  }, [])

  if (inside) return <App />

  function change(value) {
    setSignup(value)
    setError('')
  }

  async function submit(e) {
    e.preventDefault()
    const { confirm, ...body } = Object.fromEntries(new FormData(e.target))
    if (signup && confirm !== body.password) return setError('Passwords do not match.')
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`${API}/api/auth/${signup ? 'signup' : 'login'}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      })
      const data = await res.json()
      if (!res.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Check your details and try again.')
      }
      localStorage.setItem(KEY, JSON.stringify(data))
      setInside(true)
    } catch (err) {
      setError(err instanceof TypeError ? 'Cannot reach the server.' : err.message)
    }
    setBusy(false)
  }

  const type = show ? 'text' : 'password'
  return (
    <main className="gate">
      <div className="gate-hero">
        <h1>Krikbuzz Live</h1>
        <p>Every ball, live on your phone</p>
      </div>
      <div className="gate-card">
        <div className="gate-tabs">
          <button type="button" aria-pressed={!signup} onClick={() => change(false)}>Log in</button>
          <button type="button" aria-pressed={signup} onClick={() => change(true)}>Sign up</button>
        </div>
        <form key={signup ? 'signup' : 'login'} onSubmit={submit}>
          {signup && <label>Full name<input name="name" required maxLength="80" autoComplete="name" /></label>}
          <label>Email<input name="email" type="email" required autoComplete="email" /></label>
          <label>Password<input name="password" type={type} required minLength="8"
            autoComplete={signup ? 'new-password' : 'current-password'} /></label>
          {signup && <label>Confirm password<input name="confirm" type={type} required minLength="8" autoComplete="new-password" /></label>}
          <label className="gate-check"><input type="checkbox" checked={show} onChange={e => setShow(e.target.checked)} />Show password</label>
          {error && <p className="gate-error" role="alert">{error}</p>}
          <button className="gate-submit" disabled={busy}>{busy ? 'Please wait...' : signup ? 'Create account' : 'Log in'}</button>
        </form>
      </div>
    </main>
  )
}
