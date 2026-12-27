import './voicewave.css'

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition

if (Speech) {
  const box = document.createElement('div')
  box.className = 'voice-wave'
  box.setAttribute('role', 'status')
  box.hidden = true
  box.innerHTML = `
    <div class="voice-orb" aria-hidden="true">
      <i></i><i></i><i></i>
      <div class="voice-mic">
        <svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="9" y="2" width="6" height="12" rx="3"/>
          <path d="M5 10v1a7 7 0 0 0 14 0v-1M12 18v4M8 22h8"/>
        </svg>
      </div>
    </div>
    <span>Listening&#8230;</span>`
  document.body.append(box)

  const start = Speech.prototype.start
  Speech.prototype.start = function (...args) {
    const form = document.activeElement?.closest('form') || document.querySelector('main form')
    let heard = false
    const onResult = e => { if (e.results[e.results.length - 1].isFinal) heard = true }
    const onEnd = () => {
      box.hidden = true
      this.removeEventListener('result', onResult)
      this.removeEventListener('end', onEnd)
      if (!heard || !form) return
      let sent = false
      const mark = () => { sent = true }
      form.addEventListener('submit', mark)
      setTimeout(() => {
        form.removeEventListener('submit', mark)
        if (!sent && form.isConnected) form.requestSubmit()
      }, 500)
    }
    const result = start.apply(this, args)
    box.hidden = false
    this.addEventListener('result', onResult)
    this.addEventListener('end', onEnd)
    return result
  }
}
