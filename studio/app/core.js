// Forge clip studio: talking to the laptop, what is open, the words of a clip, and the player.
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)]
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const clock = t => { t = Math.max(0, Math.round(t)); const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, x = String(t % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}` }
const lasts = t => t < 90 ? `${Math.round(t)} seconds` : t < 5400 ? `${Math.round(t / 60)} minutes` : `${(t / 3600).toFixed(1)} hours`
const I = {
  home: '<path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/>',
  clips: '<rect x="3" y="4" width="7" height="16" rx="1.5"/><rect x="14" y="4" width="7" height="16" rx="1.5"/>',
  cal: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  look: '<path d="M12 3c1 4 5 5.5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 .5 1.5 1 2 2 2 .5-3-.5-5 1-8z"/>',
  link: '<path d="M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1"/>',
  file: '<path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
  drive: '<path d="M9 4h6l6 11-3 5H6l-3-5zM9 4l6 11M15 4 6 20M3 15h18"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  play: '<path d="M8 5v14l11-7z" fill="currentColor"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  find: '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
  cut: '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M8 8l12 10M8 16 20 6"/>',
  edit: '<path d="m4 20 1-4L16 5l3 3L8 19z"/>',
  undo: '<path d="M9 7 4 12l5 5M4 12h10a5 5 0 0 1 5 5v1"/>',
  back: '<path d="m14 6-6 6 6 6"/>',
  down: '<path d="m6 10 6 6 6-6"/>',
  next: '<path d="m10 6 6 6-6 6"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4.5l3 1.5"/>',
  broom: '<path d="m14 4-4 9M7 13l7 3-2 5H5z"/>',
  cc: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 14h5M15 14h2"/>',
  book: '<path d="M12 6c-2-1.5-5-2-8-1.5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5v-13C17 4 14 4.500 12 6zM12 6v13"/>',
  crowd: '<circle cx="8" cy="9" r="3"/><circle cx="16.5" cy="9.500" r="2.5"/><path d="M2.500 19c.5-3.500 3-5 5.500-5s5 1.500 5.500 5M15 14.500c3-.5 5.500 1 6.500 4"/>',
  card: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6"/>',
  text: '<path d="M4 6h16M4 12h16M4 18h9"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  gold: '<path d="m12 4 2.400 5 5.600.7-4 3.800 1 5.500-5-2.700-5 2.700 1-5.500-4-3.800 5.600-.7z"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  save: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  ear: '<path d="M8 19c0 2-3 2-3-1 0-6 2-13 8-13a5.500 5.500 0 0 1 3 10c-2 1.500-2 5-5 5M9 11a3.500 3.500 0 0 1 7 0"/>',
}
const ic = n => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[n]}</svg>`
const G = [['Hook', 30, 'The first sentence carries tension'], ['Weight', 25, 'One line people will repeat'], ['Fire', 20, 'The voice rises, the room answers'], ['Use', 15, 'It calls the hearer to act'], ['Share', 10, 'Someone would send it to a friend']]      // the playbook's score
const ST = { new: 'To choose', cutting: 'Cutting', changed: 'To cut again', review: 'To approve', back: 'Sent back', approved: 'Approved', scheduled: 'Scheduled', posted: 'Posted' }
const SIZE = { tight: 'Close', medium: 'Medium', wide: 'Wide' }, PLACES = ['Instagram', 'TikTok', 'YouTube']

/* what is open. S: every message, watched all the time. M: the one that is open, in full. */
let S = { messages: [], words: [], flyer: null, ai: false }, M = null
const church = () => S.church?.short || '', lookName = () => (church() ? church() + ' look' : 'Look')   // whose studio this is
const logo = () => `/church/logo.png?${S.church?.stamp || 0}`
function paint() { const c = S.church?.colours; if (c && paint.was !== (paint.was = JSON.stringify(c))) for (const k of ['blue', 'box', 'gold', 'cream']) document.documentElement.style.setProperty('--c-' + k, c[k]) }   // the page draws captions in the church's own colours

const s = {
  page: 'home', clip: null, filter: 'all', find: '', all: '', hits: null, link: '', err: '', busy: '', src: null, title: '', ask: '', from: '', to: '', live: '0', setup: 'teach',
  opts: { pauses: true, captions: true, headline: true, card: true }, working: null, tool: 'clean', post: 'Instagram', note: false, more: false, many: null, place: null, hour: '18:00', week: 0,
  speaker: null, health: null, folds: {}, t: 0, sel: null, undo: [], shot: 0, reader: { clip: null, a: null, b: null },
}
const cur = () => M?.clips.find(c => c.id === s.clip)
const every = () => S.messages.flatMap(m => m.clips)
const sent = id => S.messages.find(m => m.name === id)

async function ask(what, body = {}) {
  let r, d
  try { r = await fetch('/api/' + what, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); d = await r.json() } catch { throw new Error('The studio did not answer. Check that it is still running on this laptop.') }
  if (!r.ok) throw new Error(d.error || 'That did not work. Try again.')
  return d
}
const get = async path => { const r = await fetch('/api/' + path); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'That did not open.'); return r.json() }
const onClip = (what, more = {}, id = s.clip) => ask(what, { message: M.name, clip: id, ...more })

/* the words of a clip: words, pauses, “um”s, false starts and joins, as the editor shows them */
const UM = /^(u+m+|u+h+|e+r+m+|e+h+m+|h+m+|m+h*m+)[.,?!]*$/i, SMALL = /^(i|the|a|an|to|and|of|in|is|that|you|he|we|it|so|but|if|my|your)$/i
const bare = w => w.toLowerCase().replace(/[^a-z']/g, '')
function tokens(c) {
  const W = M.words, has = k => new Set(c[k] || []), D = has('drop'), gold = has('gold'), keep = has('whole'), kp = has('keep_pauses'), sure = has('checked'), fix = c.corrections || {}, out = []
  c.parts.forEach(([a, b], n) => {
    if (n) out.push({ k: 'join', x: 'joins here' })
    for (let i = a; i <= b; i++) {
      const [w, , e, p] = W[i], nx = i < b && W[i + 1]
      const k = UM.test(w) ? 'filler' : /(-|\.\.\.|…)$/.test(w) || (nx && SMALL.test(w) && bare(w) === bare(nx[0])) ? 'restart' : 'word'
      out.push({ k, i, x: fix[i] || w, gold: gold.has(i), cut: D.has(i), keep: keep.has(i), unsure: (p < .5 || i in (c.doubts || {})) && !sure.has(i) && !(i in fix), maybe: c.doubts?.[i] })
      if (nx && nx[1] - e > .7) out.push({ k: 'pause', i, x: `${(nx[1] - e).toFixed(1)}s`, cut: !kp.has(i) || D.has(i) || D.has(i + 1), keep: keep.has(i) && keep.has(i + 1) && kp.has(i) })
    }
  })
  return out
}
const said = c => { const D = new Set(c.drop || []), fix = c.corrections || {}; return c.parts.map(([a, b]) => M.words.slice(a, b + 1).map((w, i) => D.has(a + i) ? '' : fix[a + i] || w[0]).filter(Boolean).join(' ')).filter(Boolean).join(' ... ') }   // as the video says it
const wordTime = (c, i) => (c.time.find(w => w[0] >= i) || c.time.at(-1))[1]
const wordAt = (c, t) => (c.time.findLast(w => w[1] <= t + .02) || c.time[0])[0]
const shotAt = (c, t) => Math.max(0, c.shots.findLastIndex(h => h.at <= t + .01))

/* the player: the finished clip when there is one, the live picture while it cuts, or the recording framed as the cut will be */
const P = { node: null, key: '', c: null, mode: '', pv: null, k: 0, on: false, want: 0 }
const modeOf = c => s.page === 'edit' ? 'raw' : c.job?.kind === 'cut' && !c.job.waiting && c.state === 'cutting' ? 'live' : c.video ? 'cut' : 'raw'
function phoneFor(c) {                                             // kept between redraws, so the picture does not blink
  const mode = modeOf(c), key = [M.name, c.id, mode, mode === 'cut' ? c.video : ''].join('|')
  if (P.key !== key) {
    stopPlay(); P.videos?.forEach(v => { v.removeAttribute('src'); v.load() })
    Object.assign(P, { key, mode, pv: null, k: 0, videos: [], node: document.createElement('div') })
    s.t = 0
    P.node.className = 'phone ' + mode
    P.node.innerHTML = `<div class="film"></div><img class="pic" src="${esc(c.pic)}" alt=""><div class="over"><img class="lock" src="/church/logo.png" alt=""><div class="cap"></div><div class="plate"></div><div class="name"></div></div>
      <p class="wait" hidden></p><button class="play" data-a="play" aria-label="Play or pause"><span>${ic('play')}</span></button><input class="prog" type="range" min="0" step="0.05" value="0" aria-label="Place in the clip">`
    if (mode === 'cut') {
      const v = document.createElement('video'); Object.assign(v, { src: c.video, preload: 'metadata', playsInline: true }); P.videos = [v]; $('.film', P.node).append(v)
      v.onended = () => { stopPlay(); s.t = 0; v.currentTime = 0; moving() }
      v.onloadeddata = () => P.node.classList.add('ready')
      v.onerror = () => wait('This video did not open. Cut the clip again.')
    }
    if (mode === 'raw') ready(c)
  }
  P.c = c
  return P.node
}
function wait(text) { const w = $('.wait', P.node); w.hidden = !text; w.textContent = text || '' }
async function ready(c) {                                          // ask for the preview; quick after the first time
  const key = P.key, n = P.ask = (P.ask || 0) + 1
  if (!P.pv) wait('Getting the picture ready. A large camera file takes about as long as the clip.')
  try {
    const pv = await onClip('preview', {}, c.id)
    if (P.key !== key || P.ask !== n) return
    if (JSON.stringify(P.pv?.videos) !== JSON.stringify(pv.videos)) {
      const film = $('.film', P.node); film.innerHTML = ''; P.node.classList.remove('ready')
      P.videos = pv.videos.map(src => { const v = document.createElement('video'); Object.assign(v, { src, preload: 'auto', playsInline: true }); film.append(v); return v })
      P.videos[0].onloadeddata = () => P.node.classList.add('ready')
    }
    P.pv = pv; wait(''); seek(s.t)
  } catch (e) { if (P.key === key && P.ask === n) wait(e.message) }
}
const total = () => P.mode === 'cut' ? P.videos[0].duration || P.c?.secs || 1 : P.c?.secs || 1
function seek(t) {
  s.t = Math.max(0, Math.min(t, total() - .05))
  if (P.mode === 'cut') P.videos[0].currentTime = s.t
  else if (P.pv) { P.k = Math.max(0, P.pv.pieces.findLastIndex(p => p[3] <= s.t + .001)); const p = P.pv.pieces[P.k]; P.videos[p[0]].currentTime = p[1] + s.t - p[3] }
  moving()
}
function stopPlay() { P.on = false; P.videos?.forEach(v => v.pause()); cancelAnimationFrame(P.raf) }
function play() {
  if (P.on) { stopPlay(); return moving() }
  if (P.mode === 'raw' && !P.pv) return
  if (s.t >= total() - .15) seek(0)
  P.on = true
  const v = P.mode === 'cut' ? P.videos[0] : P.videos[P.pv.pieces[P.k][0]]
  v.play().catch(() => { stopPlay(); moving() }); step()
}
function step() {
  if (!P.on) return
  if (P.mode === 'cut') s.t = P.videos[0].currentTime
  else {
    const p = P.pv.pieces[P.k], v = P.videos[p[0]]
    if (v.currentTime >= p[2] - .03 || v.ended) {
      const n = P.pv.pieces[++P.k]
      if (!n) { stopPlay(); seek(0); return moving() }
      const w = P.videos[n[0]]; if (w !== v) v.pause()
      if (Math.abs(w.currentTime - n[1]) > .04) w.currentTime = n[1]
      w.play(); s.t = n[3]
    } else s.t = Math.max(p[3], p[3] + v.currentTime - p[1])
  }
  moving(); P.raf = requestAnimationFrame(step)
}
function moving() {                                                // everything that changes while it plays
  const c = P.c, n = P.node; if (!c || !n?.isConnected) return
  n.classList.toggle('on', P.on); const b = $('.play span', n), icon = P.on ? 'pause' : 'play'; if (b.dataset.i !== icon) { b.dataset.i = icon; b.innerHTML = ic(icon) }
  const bar = $('.prog', n); bar.max = total(); if (document.activeElement !== bar || P.on) bar.value = s.t; bar.style.setProperty('--at', s.t / total() * 100 + '%')
  if (P.mode === 'raw') {
    if (P.pv) {
      const now = P.videos[P.pv.pieces[P.k][0]]; P.videos.forEach(v => v.hidden = v !== now)
      const h = P.pv.crop.findLast(x => x[0] <= s.t + .001) || P.pv.crop[0], at = Math.max(0, Math.min(1, (s.t - h[0]) / Math.max(.01, h[1] - h[0]))) * (h[2].length - 1), i = Math.floor(at), a = h[2][i], z = h[2][i + 1] || a, f = at - i
      const [x, y, size] = a.map((q, j) => q + (z[j] - q) * f), tall = 100 / size, wide = tall * P.pv.wide
      now.style.cssText = `height:${tall}cqh;width:${wide}cqh;left:calc(50cqw - ${x * wide}cqh);top:${-y * tall}cqh`
    }
    const g = c.captions !== false && c.caps.find((x, i) => (x[0] <= s.t && s.t < x[1]) || (!i && s.t < x[0])), v = (c.scripture || [])[0], vt = v && wordTime(c, v[0]), hit = (c.crowd || []).find(x => { const t = wordTime(c, x.at); return s.t >= t && s.t < t + x.seconds })
    const cs = c.caption_style || 'nifemi'; n.dataset.cs = cs                                  // the caption style; the first moves a box onto the word being said
    const lit = g ? g[2].reduce((k, x, i) => i && x[2] != null && s.t >= x[2] - .04 ? i : k, 0) : 0
    const html = g ? g[2].map(([w, gold], i) => (cs === 'nifemi' ? i === lit : cs === 'forge' && gold) ? `<em>${esc(w)}</em>` : esc(w)).join(' ') : ''; const cap = $('.cap', n); if (cap.innerHTML !== html) { cap.innerHTML = html; cap.style.setProperty('--fit', 1); if (html) cap.style.setProperty('--fit', Math.min(1, cap.clientWidth / cap.scrollWidth || 1)) }
    const plate = $('.plate', n); plate.hidden = !v || s.t < vt || s.t > vt + 3; plate.textContent = v?.[1] || ''
    const low = `<b>${esc(M.sermon)}</b><span>${esc(M.speaker)}</span>`; if (n.low !== low) { n.low = low; $('.name', n).innerHTML = low }
    let k = $('.crowdpic', n); if (hit && !k) { k = document.createElement('img'); k.className = 'crowdpic'; k.alt = ''; $('.over', n).before(k) } if (k) { k.hidden = !hit; if (hit) k.src = M.crowd.find(x => x.file === hit.file)?.pic || '' }
  }
  if (!$('.shots')) return
  $('.needle').style.left = s.t / c.secs * 100 + '%'
  const i = P.on ? wordAt(c, s.t) : -1; $$('.tok.now').forEach(e => +e.dataset.w !== i && e.classList.remove('now')); if (i >= 0) $(`.tok[data-w="${i}"]`)?.classList.add('now')
}
