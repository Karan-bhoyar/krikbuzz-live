import './voicewave.css'

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition

if (Speech) {
  const box = document.createElement('div')
  box.className = 'voice-wave'
  box.setAttribute('role', 'status')
  box.hidden = true
  box.innerHTML = '<div class="voice-mic" aria-hidden="true">&#127908;</div><div class="voice-bars" aria-hidden="true">' +
    '<i></i>'.repeat(7) + '</div><span>Listening&#8230;</span>'
  document.body.append(box)

  const start = Speech.prototype.start
  Speech.prototype.start = function (...args) {
    const hide = () => { box.hidden = true }
    this.addEventListener('start', () => { box.hidden = false }, { once: true })
    this.addEventListener('end', hide, { once: true })
    this.addEventListener('error', hide, { once: true })
    return start.apply(this, args)
  }
}
