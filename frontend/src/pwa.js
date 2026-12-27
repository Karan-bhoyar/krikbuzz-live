if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js')
}

const bar = document.createElement('div')
bar.setAttribute('role', 'status')
bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:100;padding:6px;text-align:center;background:#c8102e;color:#fff;font:700 13px system-ui'
bar.textContent = 'Offline: showing the last saved score'
const update = () => { bar.hidden = navigator.onLine }
document.body.append(bar)
window.addEventListener('online', update)
window.addEventListener('offline', update)
update()
