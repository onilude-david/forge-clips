// Forge clip studio: drawing, watching the laptop, and what every button does.
let late = false                                                   // something changed while a person was typing
function draw() {
  paint()
  const el = document.activeElement, k = el?.dataset?.k, pos = k && 'selectionStart' in el ? el.selectionStart : null
  const same = $('#app').dataset.page === s.page, tops = ['#page', '.list', '.one', '.words', '.reader', '.panel'].map(q => [q, $(q)?.scrollTop || 0])
  const wait = every().filter(c => c.state === 'review').length, nav = [['home', 'Home', 'home'], ['clips', 'Clips', 'clips'], ['cal', 'Calendar', 'cal'], ['look', lookName(), 'look']], here = { edit: 'clips', read: 'clips' }[s.page] || s.page
  $('#app').innerHTML = `<nav class="rail" aria-label="Studio"><img src="/church/mark-dark.png" alt="${esc(S.church?.name || '')}">${nav.map(([p, t, i]) => `<button data-a="go" data-v="${p}" data-k="n-${p}" ${here === p ? 'aria-current="page"' : ''}>${ic(i)}${t}${p === 'clips' && wait ? `<b aria-label="${wait} to approve">${wait}</b>` : ''}</button>`).join('')}</nav><main id="page">${pages[s.page]()}</main>`
  $('#app').dataset.page = s.page; late = false; if (church()) document.title = church() + ' clip studio'
  const slot = $('[data-slot]'), c = cur()
  if (slot && c) { const was = P.on, p = phoneFor(c); p.style.cssText = slot.style.cssText; slot.replaceWith(p); if (was && P.on) P.videos.forEach((v, i) => { if (!v.hidden || P.mode === 'cut') v.play().catch(() => {}) }) } else if (P.on) stopPlay()
  if (!same && s.page === 'cal') $('.day.today')?.scrollIntoView({ inline: 'start', block: 'nearest' })
  if (same) for (const [q, y] of tops) if ($(q)) $(q).scrollTop = y
  if (k) { const e = $(`[data-k="${CSS.escape(k)}"]`); e?.focus({ preventScroll: true }); if (pos != null && e?.setSelectionRange && /text|search|url|textarea/.test(e.type)) e.setSelectionRange(pos, pos) }
  moving(); liveText()
}
const typing = () => /^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName) && !/checkbox|radio|range/.test(document.activeElement.type)
const soon = () => typing() || s.sel ? late = true : draw()

/* watching: the page asks the laptop how things stand, and redraws only when something really changed */
const still = d => JSON.stringify(d, (k, v) => k === 'job' && v ? { kind: v.kind, waiting: v.waiting, live: !!v.live, ...(v.kind === 'record' && { can: v.secs >= 10, ending: v.ending, joining: v.stage.startsWith('Putting') }) } : v)
let looking = false
async function watch(now) {
  if (looking && !now) return
  looking = true
  try {
    const d = await get('home'), was = still(S), mine = M && still(sent(M.name)); S = d
    $('#off').hidden = true
    const m = M && sent(M.name)
    if (M && !m) { M = null; if (s.page !== 'home') go('home') }
    else if (M && still(m) !== mine) await openFull(M.name)
    else if (M) for (const c of m.clips) { const x = M.clips.find(y => y.id === c.id); if (x) x.job = c.job }
    if (still(S) !== was || now) soon(); else liveText()
  } catch (e) { if (e instanceof TypeError) $('#off').hidden = false; else console.error(e) }
  looking = false
}
function liveText() {
  const jobs = Object.fromEntries([...S.messages.filter(m => m.job).map(m => [m.name, m.job]), ...every().filter(c => c.job).map(c => [c.message + '/' + c.id, c.job])])
  $$('[data-work]').forEach(e => { const j = jobs[e.dataset.work]; if (!j) return; $('.bar', e).classList.toggle('unknown', j.percent == null); $('i', e).style.width = (j.percent ?? 100) + '%'; $('p', e).textContent = new DOMParser().parseFromString(working(j), 'text/html').body.textContent })
  $$('[data-pc]').forEach(e => { const j = jobs[e.dataset.pc]; if (j) e.textContent = pct(j) })
  if (P.mode === 'live' && P.node?.isConnected) { const j = jobs[M.name + '/' + P.c.id]; if (j?.live) $('.pic', P.node).src = j.live }
}
async function openFull(name) { M = await get('message?name=' + encodeURIComponent(name)); location.hash = s.page + '/' + name }
async function openMsg(name, then = 'clips') {
  try { await openFull(name) } catch (e) { return say(e.message) }
  Object.assign(s, { filter: 'all', find: '', clip: null, more: false, many: null, reader: { clip: null, a: null, b: null } })
  go(then === 'clips' && !M.clips.length && M.how === 'hand' ? 'read' : then)
}

let sayT
const say = (t, act, fn) => { const b = $('#say'); b.textContent = t; if (act) { const x = document.createElement('button'); x.textContent = act; x.onclick = () => { b.classList.remove('on'); fn() }; b.append(x) } b.classList.add('on'); clearTimeout(sayT); sayT = setTimeout(() => b.classList.remove('on'), act ? 8000 : 4200) }
const go = p => { stopPlay(); hidePop(); flush(); Object.assign(s, { page: p, note: false, shot: 0 }); if (p === 'edit') s.undo = []; if (p === 'look') feel(); location.hash = p + (M ? '/' + M.name : ''); document.activeElement?.blur(); draw(); const h = $('#page h1'); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }) } }
const feel = () => get('health').then(h => { s.health = h; if (s.page === 'look') typing() ? late = true : draw() }).catch(() => {})
const tell = async (fn, done) => { try { const r = await fn(); await watch(true); if (done) say(done); return r } catch (e) { say(e.message); watch(true) } }

/* changing a clip: one at a time, each saved on the laptop, each undoable */
let line = Promise.resolve()
const now = (c, k) => k === 'shots' ? c.auto ? [] : c.shots.map(h => [h.word, h.size]) : k === 'cover' ? c.cover?.at ?? c.parts[0][0] : JSON.parse(JSON.stringify(c[k] ?? { corrections: {}, captions: true, card: false, headline: '', post: {} }[k] ?? []))
function change(set, undo = true) {
  const c = cur(); if (!c) return
  if (undo) s.undo.push(Object.fromEntries(Object.keys(set).map(k => [k, now(c, k)])))
  const id = c.id; hidePop()
  return line = line.then(async () => {
    try {
      const v = await onClip('edit', { set }, id), i = M.clips.findIndex(x => x.id === id); if (i < 0) return
      M.clips[i] = v; const b = sent(M.name)?.clips, j = b?.findIndex(x => x.id === id); if (j >= 0) for (const k in b[j]) b[j][k] = v[k]
      if (P.mode === 'raw' && P.c?.id === id) { P.c = v; if (['parts', 'drop', 'keep_pauses', 'shots', 'gold'].some(k => k in set)) ready(v) }
      typing() ? (late = true, moving()) : draw()
    } catch (e) { if (undo) s.undo.pop(); say(e.message); draw() }
  })
}
let lateT, later = null                                            // text fields are saved shortly after the person stops
const flush = () => { clearTimeout(lateT); if (later) { const f = later; later = null; f() } }

/* choosing words in the editor */
let drag = null
const range = () => [Math.min(...s.sel), Math.max(...s.sel)], chosen = () => { const [a, b] = range(); return s.tok.slice(a, b + 1).filter(t => t.k !== 'join') }
function showSel() { const [a, b] = s.sel ? range() : [1, 0]; $$('.tok').forEach(e => e.classList.toggle('sel', +e.dataset.i >= a && +e.dataset.i <= b)) }
function hidePop() { $('.pop')?.remove(); if (s.sel) { s.sel = null; showSel() } if (late && !typing()) draw() }
function showPop() {
  $('.pop')?.remove(); if (!s.sel) return
  const T = chosen(), one = T.length === 1 && T[0], e = $(`.tok[data-i="${range()[0]}"]`); if (!T.length || !e) return
  const r = e.getBoundingClientRect(), p = document.createElement('div'), b = (a, i, t) => `<button data-a="${a}">${ic(i)}${t}</button>`, pause = one && one.k === 'pause'
  p.className = 'pop'; p.setAttribute('role', 'toolbar'); p.setAttribute('aria-label', 'What to do with the chosen words')
  $('#heard').textContent = T.map(t => t.k === 'pause' ? 'pause' : t.x).join(' ') + (T.every(t => t.cut) ? ', not in the video' : '') + (T.some(t => t.gold) ? ', gold' : '') + (T.some(t => t.unsure) ? ', not heard clearly' : '')
  p.innerHTML = b('from', 'play', 'Play from here') + (one.unsure && one.maybe ? b('fixto', 'edit', `Change to “${esc(one.maybe)}”`) : '') + (T.some(t => t.unsure) ? b('right', 'check', 'It is right') : '') + (T.every(t => t.cut) ? b('restore', 'undo', pause ? 'Keep the pause' : 'Bring back') : T.some(t => t.keep) ? '' : b('remove', 'cut', pause ? 'Shorten' : 'Remove'))
    + (T.some(t => t.k !== 'pause') ? b('gold', 'gold', 'Gold') : '') + (T.every(t => !t.cut || t.k === 'pause') && !pause ? b('whole', 'lock', T.every(t => t.keep) ? 'Let it be cut' : 'Keep whole') : '') + (one && !pause ? b('spell', 'edit', 'Fix spelling') : '') + (s.tool === 'ref' && cur().scripture?.length && one && !pause ? b('verse', 'book', 'Verse starts here') : '')
  document.body.append(p)
  p.style.left = Math.max(8, Math.min(r.left, innerWidth - p.offsetWidth - 8)) + 'px'
  p.style.top = (r.top > 120 ? r.top - p.offsetHeight - 8 : r.bottom + 8) + 'px'
}
document.addEventListener('pointerdown', e => {
  const t = e.target.closest('.tok')
  if (t) { drag = +t.dataset.i; s.sel = e.shiftKey && s.sel ? [s.sel[0], drag] : [drag, drag]; showSel() } else if (!e.target.closest('.pop')) hidePop()
})
document.addEventListener('pointerover', e => { const t = e.target.closest?.('.tok'); if (t && drag != null) { s.sel = [s.sel[0], +t.dataset.i]; showSel() } })
document.addEventListener('pointerup', () => { if (drag != null) { drag = null; showPop() } })
document.addEventListener('keydown', e => {
  const at = e.target, step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
  if (e.key === 'Escape') {
    const back = at.closest?.('.pop'); hidePop()
    if (back) return $('[data-k="run"]')?.focus()
    if (s.note) { s.note = false; draw(); return $('[data-a="note"]')?.focus() }
  }
  const tools = step && at.tagName === 'BUTTON' && at.closest('.pop, [role=tablist]')
  if (tools) {                                                     // along a row of tools
    const L = $$('button', tools), n = L[(L.indexOf(at) + step + L.length) % L.length]
    e.preventDefault(); n.focus(); if (n.getAttribute('role') === 'tab') n.click()
    return
  }
  if (/^Arrow(Up|Down)$/.test(e.key) && at.matches?.('.ln')) {       // from line to line of the whole message
    const n = step > 0 ? at.nextElementSibling : at.previousElementSibling; e.preventDefault()
    if (n?.matches('.ln')) { at.tabIndex = -1; n.tabIndex = 0; s.at = +n.dataset.v; n.focus() }
    return
  }
  if (e.key === ' ' && /^(BODY|H1)$/.test(e.target.tagName) && $('.phone .play')) { e.preventDefault(); return play() }
  if (e.target.dataset?.k !== 'run') return
  if (/^Arrow(Left|Right)$/.test(e.key)) {
    const d = e.key === 'ArrowRight' ? 1 : -1; let b = (s.sel ? s.sel[1] : -1) + d; if (s.tok[b]?.k === 'join') b += d
    b = Math.max(0, Math.min(s.tok.length - 1, b)); s.sel = e.shiftKey && s.sel ? [s.sel[0], b] : [b, b]; showSel(); showPop()
  } else if (/^(ArrowUp|ArrowDown|Home|End)$/.test(e.key)) {          // the word above or below, the first, the last
    const L = $$('.tok'), r = $(`.tok[data-i="${s.sel ? s.sel[1] : 0}"]`).getBoundingClientRect(), off = q => Math.abs(q.top - r.top) * 4 + Math.abs(q.left - r.left)
    const near = L.map(x => [x, x.getBoundingClientRect()]).filter(([, q]) => e.key === 'ArrowDown' ? q.top > r.top + 12 : q.top < r.top - 12).sort(([, p], [, q]) => off(p) - off(q))[0]?.[0]
    const to = e.key === 'Home' ? L[0] : e.key === 'End' ? L.at(-1) : near
    if (to) { const b = +to.dataset.i; s.sel = e.shiftKey && s.sel ? [s.sel[0], b] : [b, b]; to.scrollIntoView({ block: 'nearest' }); showSel(); showPop() }
  } else if (e.key === 'Enter' && s.sel) $('.pop button')?.focus()
  else if (/^(Delete|Backspace)$/.test(e.key) && s.sel) acts.remove()
  else if (e.key === ' ') play()
  else return
  e.preventDefault()
})
const add = (k, ids) => [...new Set([...(cur()[k] || []), ...ids])].sort((a, b) => a - b), less = (k, ids) => (cur()[k] || []).filter(i => !ids.includes(i))
const words = T => T.filter(t => t.k !== 'pause').map(t => t.i), pauses = T => T.filter(t => t.k === 'pause').map(t => t.i)
const take = (T, out) => { const w = words(T), p = pauses(T), set = {}; if (w.length) set.drop = out ? add('drop', w) : less('drop', w); if (p.length) set.keep_pauses = out ? less('keep_pauses', p) : add('keep_pauses', p); return change(set) }
const rm = k => () => take(s.tok.filter(t => t.k === k && !t.cut && !t.keep), true)
const lineOf = i => M.lines.findIndex(([a, b]) => i >= a && i <= b)
const cutIt = draft => tell(async () => { flush(); await line; stopPlay(); await onClip('cut', { draft }); if (s.page === 'edit') go('clips') }, s.page === 'edit' ? 'Cutting. You can work on another clip.' : '')

const acts = {
  play, go: e => go(e.v), gohome: () => go('home'), openclips: () => go('clips'), editor: () => go('edit'), tolook: () => go('look'), toown: () => { go('look'); $('#own')?.scrollIntoView({ block: 'start' }); $('[data-k="ch-name"]')?.focus() }, logo: () => tell(() => ask('logo')), tolaptop: () => { go('look'); $('#laptop')?.scrollIntoView({ block: 'center' }) },
  openmsg: e => { s.working = null; openMsg(e.id) },
  open: async e => { await openMsg(e.m, 'home'); if (M) { s.clip = e.id; go('clips') } },
  pick: e => {
    stopPlay(); if (!$(`[data-k="l-${CSS.escape(e.id)}"]`)) Object.assign(s, { filter: 'all', find: '' })
    const was = s.page; Object.assign(s, { note: false, clip: e.id, page: 'clips' }); if (was !== 'clips') return go('clips'); draw()
    $(`[data-k="l-${CSS.escape(e.id)}"]`)?.scrollIntoView({ block: 'nearest' }); $('.one').scrollTop = 0
    if (innerWidth <= 760) $('.one').scrollIntoView({ behavior: 'smooth' })
  },
  filter: e => { s.filter = e.v; s.many = null; draw() }, clear: () => { Object.assign(s, { filter: 'all', find: '' }); draw() },

  /* adding a message */
  file: async () => { Object.assign(s, { busy: 'file', err: '' }); draw(); try { const f = await ask('pick', {}); if (f.file) chose(f) } catch (e) { s.err = e.message } s.busy = ''; draw() },
  drive: () => { window.open('https://drive.google.com/drive/', '_blank', 'noopener'); say('Find the video, choose Share, then Copy link, and paste it here.') },
  unpick: () => { Object.assign(s, { src: null, err: '' }); draw() },
  start: async () => {
    flush(); Object.assign(s, { busy: 'start', err: '' }); draw()
    try { const r = await ask('add', { ...s.src, title: s.title, speaker: s.speaker ?? S.speaker, look: s.setup === 'hand' ? '' : s.ask, from: s.from, to: s.to, back: +s.live, setup: s.setup, options: { ...s.opts, card: s.opts.card && !!S.flyer } }); Object.assign(s, { working: r.name, src: null, link: '', title: '', ask: '', from: '', to: '', live: '0', speaker: null }) } catch (e) { s.err = e.message }
    s.busy = ''; await watch(true); if (s.err) draw()
  },
  finish: e => tell(() => ask('finish', { message: e.id })),
  stopmsg: e => tell(() => ask('stop', { message: e.id })), resume: e => tell(() => ask('resume', { message: e.id })),
  jump: async e => { const i = +e.v; await openMsg(e.id, 'home'); if (!M) return; const c = M.clips.find(c => c.parts.some(([a, b]) => i >= a && i <= b)); s.find = s.all.trim(); if (c) { s.clip = c.id; return go('clips') } s.find = ''; const l = lineOf(i); s.reader = { clip: null, a: l, b: l }; go('read'); $(`[data-k="ln-${l}"]`)?.scrollIntoView({ block: 'center' }) },

  /* choosing by hand */
  'whole-msg': () => { s.reader = { clip: null, a: null, b: null }; go('read') }, part: () => { s.reader = { clip: s.clip, a: null, b: null }; s.find = ''; go('read'); $(`[data-k="ln-${lineOf(cur().parts.at(-1)[1])}"]`)?.scrollIntoView({ block: 'center' }) },
  line: e => {
    const n = s.at = +e.v, r = s.reader, q = s.find.trim()
    if (r.a == null) r.a = r.b = n; else if (r.a === r.b && r.a === n) r.a = r.b = null; else if (n < r.a) r.a = n; else if (n > r.b) r.b = n; else r.a = r.b = n
    if (q) s.find = ''; draw(); if (q) $(`[data-k="ln-${n}"]`)?.scrollIntoView({ block: 'center' })
  },
  clearlines: () => { Object.assign(s.reader, { a: null, b: null }); draw() },
  makeclip: () => tell(async () => {
    const r = s.reader, a = M.lines[r.a][0], b = M.lines[r.b][1]
    if (r.clip) { s.clip = r.clip; go('edit'); return change({ parts: [...cur().parts, [a, b]] }) }
    const c = await ask('new', { message: M.name, a, b }); await openFull(M.name); s.clip = c.id; s.filter = 'all'; go('edit')
  }),
  more: () => { s.more = !s.more; draw(); $('[data-k="look"]')?.focus() }, findmore: () => tell(() => ask('suggest', { message: M.name, look: '' })),

  /* cutting, approving, planning */
  cutdraft: () => cutIt(true), cutfinal: () => cutIt(false), stopcut: () => tell(() => onClip('stopcut')),
  many: () => { s.many = s.many ? null : []; draw() }, tick: e => { s.many = s.many.includes(e.id) ? s.many.filter(x => x !== e.id) : [...s.many, e.id]; draw() },
  cutmany: () => { const L = s.many; s.many = null; stopPlay(); return tell(async () => { for (const id of L) await onClip('cut', { draft: true }, id) }, `${L.length} ${L.length === 1 ? 'clip is' : 'clips are'} in the queue. You can leave it working.`) },
  cuttop: () => { s.many = M.clips.filter(c => c.state === 'new').slice(0, 3).map(c => c.id); acts.cutmany() },
  saveall: () => tell(async () => { for (const c of M.clips) if (c.final && ['approved', 'scheduled'].includes(c.state)) await onClip('save', {}, c.id) }).then(() => say(`Saved in ${S.films || 'Videos'}, in the folder “${esc(church())} clips”.`, 'Open the folder', () => ask('reveal'))),
  bringback: e => tell(() => onClip('off', { off: false }, e.id)), again: () => tell(() => onClip('again'), 'Sent to the lead again.'),
  no: () => { const id = s.clip, t = cur().title; tell(() => onClip('off', { off: true })).then(() => say(`“${t}” is off the list.`, 'Bring it back', () => tell(() => onClip('off', { off: false }, id)))) },
  approve: () => tell(() => onClip('approve'), cur().final ? 'Approved. Now it can be given a posting day.' : 'Approved. The final is being made.'),
  note: () => { s.note = !s.note; draw(); $('[data-k="notebox"]')?.focus() },
  tocal: () => { const c = cur(); s.place = c.message + '/' + c.id; if (c.day) { const d = new Date(), a = new Date(d.getFullYear(), d.getMonth(), d.getDate() - d.getDay()); s.week = Math.floor((new Date(c.day + 'T12:00') - a) / 6048e5) } go('cal') },
  toapprove: () => { const c = every().find(c => c.state === 'review'); acts.open({ m: c.message, id: c.id }) },
  unfold: e => { s.folds[e.v] = true; draw() },
  week: e => { s.week = +e.v ? s.week + +e.v : 0; draw() }, place: e => { s.place = e.v; draw() },
  put: e => { const [m, k] = s.place.split('/'); tell(() => ask('plan', { message: m, clip: k, day: e.v, hour: s.hour }), `Set for ${dated(e.v)} at ${hour(s.hour)}.`) },
  unplan: () => tell(() => onClip('plan', { day: null }), 'Taken off the calendar. It is still approved.'), posted: () => tell(() => onClip('posted', { posted: true }), 'Marked as posted.'), unposted: () => tell(() => onClip('posted', { posted: false })),
  save: async () => { try { const r = await onClip('save'); say(`Saved in ${S.films || 'Videos'}, in the folder “${esc(church())} clips”, as “${r.file}”.`, 'Open the folder', () => ask('reveal')) } catch (e) { say(e.message) } },
  copytext: async () => { const c = cur(), p = PLACES.find(x => c.post[x]), t = c.post[s.post] ? s.post : p; try { await navigator.clipboard.writeText(c.post[t]); say(`The ${t} text is copied.`, ...(PLACES.filter(x => x !== t && c.post[x]).length ? ['Copy the next one', () => { s.post = PLACES[(PLACES.indexOf(t) + 1) % 3]; acts.copytext() }] : [])) } catch { say('The text could not be copied. Open Edit, then Post text.') } },

  /* editing */
  undo: () => { const u = s.undo.pop(); if (u) change(u, false) },
  tool: e => { flush(); s.tool = e.v; draw() }, posttab: e => { flush(); s.post = e.v; draw() },
  remove: () => { const T = chosen(); if (T.some(t => t.keep)) { hidePop(); return say('Those words are marked “Keep whole”. Unmark them first.') } take(T, true) }, restore: () => take(chosen(), false),
  gold: () => { const w = words(chosen()), g = cur().gold || []; change({ gold: w.every(i => g.includes(i)) ? less('gold', w) : add('gold', w) }) },
  whole: () => { const T = chosen(), w = words(T), on = !T.every(t => t.keep); change(on ? { whole: add('whole', w), keep_pauses: add('keep_pauses', pauses(T)) } : { whole: less('whole', w) }) },
  right: () => change({ checked: add('checked', chosen().filter(t => t.unsure).map(t => t.i)) }),
  fixto: () => { const t = chosen()[0]; change({ corrections: { ...cur().corrections, [t.i]: t.maybe } }) },
  verse: () => change({ scripture: [[chosen()[0].i, cur().scripture[0][1]]] }), useref: () => change({ scripture: [[cur().time[0][0], cur().maybe]] }),
  spell: () => { const p = $('.pop'); p.innerHTML = `<form data-form="spell" class="row"><input class="text" aria-label="Correct spelling" value="${esc(chosen()[0].x)}" maxlength="40"><button class="btn main">Save</button></form>`; $('input', p).select() },
  from: () => { const i = chosen()[0].i; stopPlay(); seek(Math.max(0, wordTime(cur(), i) - .05)); play(); $('.pop')?.remove() },
  'rm-pause': rm('pause'), 'rm-filler': rm('filler'), 'rm-restart': rm('restart'),
  before: () => { const p = cur().parts, l = lineOf(p[0][0]), at = M.lines[l][0] < p[0][0] ? l : l - 1; change({ parts: [[M.lines[Math.max(0, at)][0], p[0][1]], ...p.slice(1)] }) },
  after: () => { const p = cur().parts, z = p.at(-1), l = lineOf(z[1]), at = M.lines[l][1] > z[1] ? l : l + 1; change({ parts: [...p.slice(0, -1), [z[0], M.lines[Math.min(M.lines.length - 1, at)][1]]] }) },
  shot: e => { s.shot = +e.v; seek(cur().shots[s.shot].at + .02); draw() },
  size: e => { const h = cur().shots.map(x => [x.word, x.size]); h[s.shot][1] = e.v; change({ shots: h }) }, autoshots: () => change({ shots: [] }),
  cover: () => { change({ cover: wordAt(cur(), s.t) }); say('This moment is the cover. You see it after the next cut.') },
  crowdadd: () => tell(() => ask('crowd', { message: M.name })).then(() => openFull(M.name)).then(draw),
  putcrowd: e => change({ crowd: [...(cur().crowd || []), { file: M.crowd[+e.v].file, at: wordAt(cur(), s.t) }] }), uncrowd: e => change({ crowd: cur().crowd.filter((_, i) => i !== +e.v) }),
  rewrite: async () => { flush(); s.busy = 'rewrite'; draw(); try { const id = s.clip, before = now(cur(), 'post'), v = await onClip('rewrite'); s.undo.push({ post: before }); const i = M.clips.findIndex(c => c.id === id); if (i >= 0) M.clips[i] = v } catch (e) { say(e.message) } s.busy = ''; draw() },
  space: async () => { s.busy = 'space'; draw(); try { const r = await ask('space'); Object.assign(s.health, r); say(`Done. ${gb(r.won)} is free again.`) } catch (e) { say(e.message) } s.busy = ''; watch(true) },
  flyer: () => tell(() => ask('flyer')), unword: e => tell(() => ask('words', { words: S.words.filter((_, i) => i !== +e.v) })),
}
const chose = f => { Object.assign(s, { src: f, title: s.title || f.name, working: null, err: '' }); if (f.link && !f.live && f.seconds > 3600) s.folds.part = true }   // a long stream: say which part, so only that is fetched

document.addEventListener('click', e => { const b = e.target.closest('[data-a]'); if (b && !b.disabled) acts[b.dataset.a](b.dataset) })
document.addEventListener('input', e => {
  const d = e.target.dataset, v = e.target.value
  if (e.target.matches('.prog')) { if (P.on) stopPlay(); return seek(+v) }
  if (d.text) {
    s[d.text] = v; if (d.text === 'link') s.err = ''
    if (d.text === 'find') { s.filter = 'all'; draw() }
    if (d.text === 'all') { s.hits = null; draw(); clearTimeout(s.findT); if (v.trim().length > 1) s.findT = setTimeout(async () => { const h = await get('find?q=' + encodeURIComponent(v)).catch(() => []); if (s.all === v) { s.hits = h; draw() } }, 250) }
  }
  if (d.late) {
    const c = cur(), set = d.late === 'ref' ? { scripture: v.trim() ? [[c.scripture?.[0]?.[0] ?? c.time[0][0], v]] : [] } : d.late === 'post' ? { post: { ...c.post, [s.post]: v } } : { [d.late]: v }
    if (d.late === 'post') c.post = set.post
    clearTimeout(lateT); later = () => change(set); lateT = setTimeout(flush, 700)
  }
})
document.addEventListener('change', e => {
  const d = e.target.dataset
  if ('switch' in d) return openMsg(e.target.value, s.page === 'read' ? 'read' : 'clips')
  if (d.opt) s.opts[d.opt] = e.target.checked
  if (d.clip) change({ [d.clip]: e.target.checked })
  if (d.clipv) change({ [d.clipv]: e.target.value })
  if (d.set) { s[d.set] = e.target.value; draw() }
})
document.addEventListener('toggle', e => { const k = e.target.dataset?.fold; if (k) s.folds[k] = e.target.open }, true)
document.addEventListener('focusout', () => setTimeout(() => { if (late && !typing() && !s.sel) draw() }, 60))
document.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.classList.add('gone') }, true)
document.addEventListener('submit', e => {
  e.preventDefault()
  ;({
    async add() {
      if (s.src) return acts.start()
      if (!s.link.trim()) { s.err = 'Paste a link first, or choose a file.'; draw(); return $('[data-k="link"]').focus() }
      Object.assign(s, { busy: 'link', err: '' }); draw()
      try { chose(await ask('check', { link: s.link })) } catch (x) { s.err = x.message }
      s.busy = ''; draw(); if (s.err) $('[data-k="link"]').focus()
    },
    church() { const f = e.target; tell(() => ask('church', { name: f.name.value, short: f.short.value, speaker: f.speaker.value, place: f.place.value, colours: Object.fromEntries(HUES.map(([k]) => [k, f[k].value])) }), 'Saved. The next clip you cut carries it.') },
    word() { const v = e.target.word.value.trim(); e.target.word.value = ''; if (v) tell(() => ask('words', { words: [...S.words, v] })).then(() => { draw(); $('[data-k="word"]').focus() }) },
    more() { const look = e.target.look.value.trim(); s.more = false; document.activeElement.blur(); tell(() => ask('suggest', { message: M.name, look })) },
    line() { const f = e.target, set = { sermon: f.sermon.value, speaker: f.speaker.value }; document.activeElement.blur(); tell(() => ask('line', { message: M.name, ...set }).then(() => openFull(M.name)), 'Saved for every clip. Clips cut with the old words need a new cut.') },
    back() { const v = e.target.note.value.trim(); if (v) { s.note = false; document.activeElement.blur(); tell(() => onClip('back', { note: v }), 'Sent back with your note.') } },
    spell() { const t = chosen()[0], v = $('input', e.target).value.trim(); document.activeElement.blur(); if (v) change({ corrections: { ...cur().corrections, [t.i]: v } }) },
  })[e.target.dataset.form]()
})
addEventListener('resize', hidePop)
addEventListener('dragover', e => e.preventDefault())
addEventListener('drop', e => {                                    // the browser hides where a dropped file lives, so it is copied in
  e.preventDefault(); const f = e.dataTransfer.files[0]
  if (!f || s.page !== 'home' || s.busy || s.src) return
  Object.assign(s, { busy: 'drop', err: '' }); draw()
  const x = new XMLHttpRequest(); x.open('PUT', '/api/drop?name=' + encodeURIComponent(f.name))
  x.upload.onprogress = p => { const t = $('#dropping'); if (t) t.textContent = `Copying the file, ${Math.round(100 * p.loaded / p.total)}%` }
  x.onloadend = () => { let d = {}; try { d = JSON.parse(x.responseText) } catch {} if (x.status === 200) chose(d); else s.err = d.error || 'The file was not copied. Use “Choose a file” instead.'; s.busy = ''; draw() }
  x.send(f)
})
addEventListener('beforeunload', flush)

;(async () => {
  const [p, name] = decodeURIComponent(location.hash.slice(1)).split('/')
  draw(); await watch(true)
  const m = sent(name) || S.messages.find(m => m.ready && m.clips.length) || S.messages.find(m => m.ready)
  if (pages[p] && p !== 'edit') s.page = p
  if (m?.ready) await openFull(m.name).catch(() => {})
  if (s.page === 'look') feel()
  const busy = S.messages.find(x => x.job); if (busy) s.working = busy.name
  draw(); setInterval(watch, 1500)
})()
