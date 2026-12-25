import { useCallback, useEffect, useState } from 'react'
import './App.css'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const MATCH = `${API}/api/matches/demo`
const WS = `${API.replace(/^http/, 'ws')}/ws?matchId=demo`
const TABS = ['Live', 'Scorecard', 'Predict', 'Chat', 'Ask']

async function request(url, { token, body } = {}) {
  const res = await fetch(url, {
    method: body ? 'POST' : 'GET',
    headers: {
      ...(body && { 'Content-Type': 'application/json' }),
      ...(token && { Authorization: `Bearer ${token}` })
    },
    body: body && JSON.stringify(body)
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(d => `${d.loc.at(-1)}: ${d.msg}`).join('. ')
      : data.detail
    throw Object.assign(new Error(detail || 'Request failed. Try again.'), { status: res.status })
  }
  return data
}

function saved() {
  try { return JSON.parse(localStorage.getItem('krikbuzz_session')) } catch { return null }
}

const addMessages = (old, more) =>
  [...new Map([...old, ...more].map(m => [m.id, m])).values()].sort((a, b) => a.id - b.id).slice(-100)

function useMatch() {
  const [balls, setBalls] = useState([])
  const [chat, setChat] = useState([])
  const [status, setStatus] = useState(null)
  const [online, setOnline] = useState(false)

  useEffect(() => {
    let socket, timer, stopped = false, lastSeq = null

    async function connect() {
      try {
        if (lastSeq === null) {
          const { balls: history } = await request(`${MATCH}/balls?since=0&limit=30`)
          if (stopped) return
          lastSeq = history.at(-1)?.seq || 0
          setBalls(history.slice(-30).reverse())
        }
        if (stopped) return
        socket = new WebSocket(`${WS}&since=${lastSeq}`)
        socket.onopen = () => {
          setOnline(true)
          request(`${MATCH}/chat`).then(d => setChat(c => addMessages(c, d.messages))).catch(() => {})
        }
        socket.onmessage = event => {
          const data = JSON.parse(event.data)
          if (data.type === 'ball' && data.seq > lastSeq) {
            lastSeq = data.seq
            setBalls(old => [data, ...old].slice(0, 30))
          } else if (data.type === 'commentary') {
            setBalls(old => old.map(b => b.seq === data.seq ? { ...b, commentary: data.commentary } : b))
          } else if (data.type === 'chat') {
            setChat(old => addMessages(old, [data]))
          }
        }
        socket.onclose = () => {
          if (stopped) return
          setOnline(false)
          timer = setTimeout(connect, 2000)
        }
      } catch {
        if (!stopped) timer = setTimeout(connect, 2000)
      }
    }
    connect()
    return () => { stopped = true; clearTimeout(timer); socket?.close() }
  }, [])

  const seq = balls[0]?.seq
  useEffect(() => {
    request(`${MATCH}/status`).then(setStatus).catch(() => {})
  }, [seq])

  // Keep both scorecards in the offline cache.
  const over = status && `${status.game}-${status.innings}-${status.overs.split('.')[0]}`
  useEffect(() => {
    if (over) [1, 2].forEach(n => request(`${MATCH}/scorecard?innings=${n}`).catch(() => {}))
  }, [over])

  return { balls, chat, setChat, status, online }
}

function Auth({ onDone }) {
  const [signup, setSignup] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError('')
    const body = Object.fromEntries(new FormData(e.target))
    try {
      onDone(await request(`${API}/api/auth/${signup ? 'signup' : 'login'}`, { body }))
    } catch (err) { setError(err.message) }
    setBusy(false)
  }

  return (
    <form className="stack" onSubmit={submit}>
      <h2>{signup ? 'Create your account' : 'Sign in to take part'}</h2>
      {signup && <label>Name<input name="name" required maxLength="80" autoComplete="name" /></label>}
      <label>Email<input name="email" type="email" required autoComplete="email" /></label>
      <label>Password<input name="password" type="password" required minLength="8"
        autoComplete={signup ? 'new-password' : 'current-password'} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <button disabled={busy}>{busy ? 'Please wait…' : signup ? 'Create account' : 'Sign in'}</button>
      <button type="button" className="link" onClick={() => setSignup(!signup)}>
        {signup ? 'I already have an account' : 'Create a new account'}
      </button>
    </form>
  )
}

function Feed({ balls }) {
  if (!balls.length) return <p>Waiting for the first ball…</p>
  return (
    <ol className="feed">
      {balls.map(b => {
        const mark = b.isWicket ? 'W' : !b.isLegal ? 'Wd' : b.runs
        return (
          <li key={b.seq}>
            <span className={`chip ${b.isWicket ? 'out' : b.runs >= 4 ? 'four' : ''}`}>{mark}</span>
            <div>
              <strong>{b.over - 1}.{b.ball} {b.bowler} to {b.batter}</strong>
              <p>{b.commentary || (b.isWicket ? 'Wicket' : `${b.totalRuns} run(s)`)}</p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function Table({ title, columns, rows }) {
  return (
    <div className="scroll">
      <table>
        <caption>{title}</caption>
        <thead><tr>{columns.map(([label]) => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{rows.map(row => (
          <tr key={row.key ?? row.player}>{columns.map(([label, key]) => <td key={label}>{row[key]}</td>)}</tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function Scorecard({ status, seq }) {
  const [innings, setInnings] = useState(1)
  const [card, setCard] = useState(null)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState(null)

  useEffect(() => {
    request(`${MATCH}/summary?innings=${innings}`).then(setSummary).catch(() => setSummary(null))
  }, [innings, status.game, status.innings, status.completed])

  useEffect(() => {
    let current = true
    request(`${MATCH}/scorecard?innings=${innings}`)
      .then(d => { if (current) { setCard(d); setError('') } })
      .catch(e => current && setError(e.message))
    return () => { current = false }
  }, [innings, seq])

  return (
    <>
      <div className="row">{[1, 2].map(n => (
        <button key={n} aria-pressed={innings === n} onClick={() => setInnings(n)}>
          {n === 1 ? status.teamA : status.teamB}
        </button>
      ))}</div>
      {summary?.summary && <>
        <h2>Innings summary</h2>
        <p>{summary.summary}</p>
        <ul>{summary.highlights.map(h => <li key={h}>{h}</li>)}</ul>
      </>}
      {error ? <p className="error" role="alert">{error}</p>
        : !card ? <p>Loading scorecard…</p>
        : !card.batting.length ? <p>This innings has not started.</p>
        : <>
          <Table title={`${card.runs}/${card.wickets} in ${card.overs} overs`}
            columns={[['Batter', 'player'], ['', 'status'], ['R', 'runs'], ['B', 'balls'], ['4s', 'fours'], ['6s', 'sixes'], ['SR', 'strike_rate']]}
            rows={card.batting} />
          <Table title="Bowling"
            columns={[['Bowler', 'player'], ['O', 'overs'], ['R', 'runs'], ['W', 'wickets'], ['Econ', 'economy']]}
            rows={card.bowling} />
        </>}
    </>
  )
}

function Predict({ status, session, onAuth, onExpired }) {
  const [picks, setPicks] = useState({})
  const [note, setNote] = useState('')
  const [board, setBoard] = useState(null)
  const next = status.nextOver
  const key = `${status.game}-${next.innings}-${next.over}`

  useEffect(() => {
    request(`${MATCH}/leaderboard`).then(d => setBoard(d.leaderboard)).catch(() => setBoard([]))
  }, [key])

  async function predict(bucket) {
    try {
      await request(`${MATCH}/predictions`, { token: session.token, body: { ...next, bucket } })
      setPicks(p => ({ ...p, [key]: bucket }))
      setNote(`Saved ${bucket} for over ${next.over}.`)
    } catch (err) {
      if (err.status === 401) onExpired()
      setNote(err.message)
    }
  }

  return (
    <>
      {session ? <>
        <h2>Runs in over {next.over}, innings {next.innings}?</h2>
        <div className="row">{['0-5', '6-10', '11+'].map(b => (
          <button key={b} aria-pressed={picks[key] === b} disabled={!!picks[key]} onClick={() => predict(b)}>{b}</button>
        ))}</div>
        <p role="status">{note || 'Locks when the over starts. 10 points if right, 3 if one range off.'}</p>
      </> : <Auth onDone={onAuth} />}
      <h2>Leaderboard</h2>
      {!board ? <p>Loading…</p> : !board.length ? <p>No predictions yet. Be the first.</p> : (
        <Table title="Top fans" columns={[['#', 'rank'], ['Fan', 'player'], ['Points', 'points']]}
          rows={board.map(r => ({ ...r, player: r.name, key: r.userId }))} />
      )}
    </>
  )
}

function Send({ label, path, field, voice, session, onAuth, onExpired, onResult }) {
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (!session) return <Auth onDone={onAuth} />

  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition
  function listen() {
    const mic = new Speech()
    mic.lang = 'en-IN'
    mic.onresult = e => setText(e.results[0][0].transcript)
    mic.onerror = () => setError('Could not hear you. Check microphone permission.')
    mic.start()
  }

  async function submit(e) {
    e.preventDefault()
    if (!text.trim()) return
    setBusy(true); setError('')
    try {
      onResult(await request(`${MATCH}/${path}`, { token: session.token, body: { [field]: text.trim() } }))
      setText('')
    } catch (err) {
      if (err.status === 401) onExpired()
      setError(err.message)
    }
    setBusy(false)
  }

  return (
    <form onSubmit={submit}>
      <div className="row">
        <input aria-label={label} placeholder={label} value={text} maxLength="500" onChange={e => setText(e.target.value)} />
        <button disabled={busy}>{busy ? 'Sending…' : 'Send'}</button>
        {voice && Speech && <button type="button" onClick={listen}>Speak</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}

export default function App() {
  const { balls, chat, setChat, status, online } = useMatch()
  const [tab, setTab] = useState('Live')
  const [session, setSession] = useState(saved)
  const [answer, setAnswer] = useState('')

  const save = useCallback(value => {
    setSession(value)
    value ? localStorage.setItem('krikbuzz_session', JSON.stringify(value))
      : localStorage.removeItem('krikbuzz_session')
  }, [])
  const auth = { session, onAuth: save, onExpired: () => save(null) }

  return (
    <div className="app">
      <header>
        <h1>Krikbuzz Live</h1>
        {session && <button className="link" onClick={() => save(null)}>Sign out {session.user.name}</button>}
      </header>

      <section className="board" aria-label="Scoreboard">
        {!status ? <p>Connecting to the match…</p> : <>
          <p>{status.battingTeam} batting, innings {status.innings}</p>
          <p className="score" key={`${status.runs}-${status.wickets}`}>{status.runs}/{status.wickets}</p>
          <p>Overs {status.overs}. Run rate {status.run_rate}{status.target ? `. Target ${status.target}` : ''}</p>
          {status.result && <p><strong>{status.result}</strong></p>}
        </>}
        <p className="conn" role="status">{online ? '● Live' : '○ Reconnecting…'}</p>
      </section>

      <nav aria-label="Match sections">
        {TABS.map(t => <button key={t} aria-current={tab === t ? 'page' : undefined} onClick={() => setTab(t)}>{t}</button>)}
      </nav>

      <main>
        {tab === 'Live' && <Feed balls={balls} />}
        {tab === 'Scorecard' && status && <Scorecard status={status} seq={balls[0]?.seq} />}
        {tab === 'Predict' && status && <Predict status={status} {...auth} />}
        {tab === 'Chat' && <>
          <ul className="chat" aria-live="polite">
            {chat.length ? chat.map(m => <li key={m.id}><strong>{m.name}</strong> {m.text}</li>)
              : <li>No messages yet. Start the conversation.</li>}
          </ul>
          <Send label="Write a message" path="chat" field="text" {...auth}
            onResult={m => setChat(old => addMessages(old, [m]))} />
        </>}
        {tab === 'Ask' && <>
          <h2>Ask the match</h2>
          <p>Try “Who is the top scorer?” or “How many wickets has Starc taken?”</p>
          <Send label="Your question" path="ask" field="question" voice {...auth} onResult={d => {
            setAnswer(d.answer)
            window.speechSynthesis?.speak(new SpeechSynthesisUtterance(d.answer))
          }} />
          <p className="answer" role="status">{answer}</p>
        </>}
      </main>
    </div>
  )
}