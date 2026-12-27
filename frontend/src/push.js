const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const button = document.createElement('button')
button.type = 'button'
button.style.cssText = 'padding:8px 12px;border-radius:99px;border:1px solid #cfdae7;background:#fff;color:#071a2f;font:700 12px system-ui'
const label = on => { button.textContent = on ? 'Alerts on' : 'Wicket alerts' }
label(false)

const getSub = async () => (await navigator.serviceWorker.ready).pushManager.getSubscription()

button.onclick = async () => {
  button.disabled = true
  try {
    const old = await getSub()
    if (old) {
      await old.unsubscribe()
      label(false)
    } else {
      if (await Notification.requestPermission() !== 'granted') throw new Error('Allow notifications in your browser settings')
      const res = await fetch(`${API}/api/push/key`)
      if (!res.ok) throw new Error('Notifications are not set up on the server')
      const { key } = await res.json()
      const reg = await navigator.serviceWorker.ready
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key })
      const { token } = JSON.parse(localStorage.getItem('krikbuzz_session'))
      const saved = await fetch(`${API}/api/push/subscribe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify(sub)
      })
      if (!saved.ok) {
        await sub.unsubscribe()
        throw new Error('Could not save. Please log in again.')
      }
      label(true)
    }
  } catch (err) {
    alert(err.message)
  }
  button.disabled = false
}

if (import.meta.env.PROD && 'serviceWorker' in navigator && 'PushManager' in window) {
  getSub().then(sub => label(Boolean(sub)))
  setInterval(() => {
    const header = document.querySelector('.app header')
    if (header && !header.contains(button)) header.append(button)
  }, 500)
}
