// AVA WhatsApp bridge
import * as lib from '@whiskeysockets/baileys'
import pino from 'pino'
import readline from 'node:readline'
import fs from 'node:fs'

const make = lib.makeWASocket || lib.default?.makeWASocket || lib.default
const [, , owner, allowedList] = process.argv
const allowed = new Set((allowedList || owner).split(','))
const out = (o) => process.stdout.write(JSON.stringify(o) + '\n')
const note = (msg) => out({ type: 'log', msg })
const num = (jid) => (jid || '').split('@')[0].split(':')[0]
const started = Date.now() / 1000
const sent = new Set()
const seen = new Set()
const lids = new Map()   // hidden WhatsApp id -> phone number, for people AVA wrote to
try { for (const [k, v] of JSON.parse(fs.readFileSync('./lids.json'))) lids.set(k, v) } catch {}
let sock
let isOpen = false

function contacts() {
  try {
    const all = JSON.parse(fs.readFileSync('./contacts.json', 'utf8'))
    return new Set(Object.keys(all).filter((n) => all[n].active))
  } catch { return new Set() }
}
let retries = 0

async function handle(m, type) {
  const key = m.key
  const jid = key.remoteJid || ''
  if (jid.endsWith('@g.us') || jid.endsWith('@broadcast') || jid.endsWith('@newsletter')) return
  if (sent.has(key.id) || seen.has(key.id)) return
  const when = Number(m.messageTimestamp?.toNumber?.() ?? m.messageTimestamp ?? 0)
  if (type !== 'notify' && when < started - 5) return
  let body = m.message
  body = body?.ephemeralMessage?.message || body?.deviceSentMessage?.message || body
  const text = body?.conversation || body?.extendedTextMessage?.text
  const voice = body?.audioMessage
  // AVA_FILES: documents from the owner
  const doc = body?.documentMessage || body?.documentWithCaptionMessage?.message?.documentMessage
  if (!text && !voice && !doc) {
    if (!key.fromMe && body) note('a message without text was ignored (only text works)')
    return
  }
  if (text?.startsWith('[AVA] ')) return
  seen.add(key.id)
  const ids = [jid, key.remoteJidAlt, key.senderPn].map(num).filter(Boolean)
  if (lids.has(num(jid))) ids.push(lids.get(num(jid)))
  if (jid.endsWith('@lid')) {
    try {
      const pn = await sock.signalRepository?.lidMapping?.getPNForLID?.(jid)
      if (pn) ids.push(num(pn))
    } catch {}
  }
  if (key.fromMe) {
    const mine = [num(sock.user?.id), num(sock.user?.lid)]
    if (!ids.some((n) => mine.includes(n))) {
      const active = contacts()
      const other = text && ids.find((n) => active.has(n))
      if (other) return out({ type: 'takeover', number: other })
      note('your message in another chat was ignored; write in your own chat')
      return
    }
  } else if (!ids.some((n) => allowed.has(n) && n !== owner)) {
    const active = contacts()
    const person = text && ids.find((n) => active.has(n))
    if (person) return out({ type: 'contact', number: person, text: text.slice(0, 2000) })
    note('ignored a message from ' + ids.join('/') + ' (not in the allowed list)')
    return
  }
  if (doc) {
    if (Number(doc.fileLength?.toNumber?.() ?? doc.fileLength ?? 0) > 20e6) return note('file too large')
    const data = await lib.downloadMediaMessage({ key, message: { documentMessage: doc } }, 'buffer', {})
    fs.mkdirSync('./files', { recursive: true })
    const file = './files/' + String(key.id).replace(/[^\w-]/g, '')
    fs.writeFileSync(file, data, { mode: 0o600 })
    return out({ type: 'message', from: jid, text: '', file, name: doc.fileName || 'file',
      caption: doc.caption || '' })
  }
  if (voice) {
    if (Number(voice.fileLength?.toNumber?.() ?? voice.fileLength ?? 0) > 15e6) return note('voice message too long')
    const data = await lib.downloadMediaMessage(m, 'buffer', {})
    fs.mkdirSync('./media', { recursive: true })
    const file = './media/' + String(key.id).replace(/[^\w-]/g, '') + '.ogg'
    fs.writeFileSync(file, data, { mode: 0o600 })
    return out({ type: 'message', from: jid, text: '', audio: file })
  }
  out({ type: 'message', from: jid, text })
}

async function start() {
  try { sock?.ev.removeAllListeners?.(); sock?.ws?.close?.() } catch {}
  try {
    const old = JSON.parse(fs.readFileSync('./session/creds.json', 'utf8'))
    if (!old.registered && !old.account) fs.rmSync('./session', { recursive: true, force: true })
  } catch {}
  const { state, saveCreds } = await lib.useMultiFileAuthState('./session')
  // AVA_FAST: use the saved version at once, refresh it in the background
  let version
  try { version = JSON.parse(fs.readFileSync('./version.json', 'utf8')) } catch {}
  const fresh = lib.fetchLatestBaileysVersion()
    .then((r) => { fs.writeFileSync('./version.json', JSON.stringify(r.version)); return r.version })
    .catch(() => undefined)
  if (!version) version = await Promise.race([fresh, new Promise((done) => setTimeout(done, 3000))])
  sock = make({ auth: state, logger: pino({ level: 'silent' }), markOnlineOnConnect: false,
    ...(version ? { version } : {}) })
  sock.ev.on('creds.update', saveCreds)
  sock.ev.on('messages.update', (list) => {
    for (const u of list) {
      if (u.key?.fromMe && u.update?.status) out({ type: 'receipt', msg: u.key.id, status: u.update.status })
    }
  })
  let asked = false
  sock.ev.on('connection.update', async (u) => {
    if (u.qr && !state.creds.registered && !asked) {
      asked = true
      try { out({ type: 'pair', code: await sock.requestPairingCode(owner) }) }
      catch (e) { out({ type: 'error', msg: 'pairing failed: ' + e.message }) }
    }
    if (u.connection === 'open') { isOpen = true; retries = 0; out({ type: 'status', msg: 'connected' }) }
    if (u.connection === 'close') {
      isOpen = false
      const code = u.lastDisconnect?.error?.output?.statusCode
      note('connection closed, code ' + code)
      if (code === 440) {
        out({ type: 'error', msg: 'another AVA is already using this WhatsApp session; stop it first' })
        process.exit(1)
      }
      if (code === lib.DisconnectReason.loggedOut) {
        out({ type: 'error', msg: 'logged out: delete ~/.ava/whatsapp/session and pair again' })
        process.exit(1)
      }
      if (code === 515) return setTimeout(start, 200)
      if (++retries > 8) {
        out({ type: 'error', msg: 'cannot connect (code ' + code + ')' })
        process.exit(1)
      }
      setTimeout(start, 1000 * retries)
    }
  })
  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    for (const m of messages) {
      try { await handle(m, type) } catch (e) { note('read failed: ' + e.message) }
    }
  })
}

// AVA_LOGOUT: remove the linked device when the owner asks
let leaving = false
// logout() closes the connection at once and the bridge exits, so report on exit too
process.on('exit', () => { if (leaving) fs.writeFileSync('./logout_done', 'ok') })
setInterval(async () => {
  if (!fs.existsSync('./logout_request') || !sock) return
  fs.rmSync('./logout_request', { force: true })
  leaving = true
  try { await sock.logout(); fs.writeFileSync('./logout_done', 'ok') }
  catch (e) { leaving = false; fs.writeFileSync('./logout_done', 'failed') }
}, 2000)

const online = async () => {
  for (let i = 0; !isOpen && i < 600; i++) await new Promise((r) => setTimeout(r, 1000))
}
const deliver = async (line) => {
  let cmd
  try {
    cmd = JSON.parse(line)
    if (cmd.type !== 'send') return
    await online()
    let to = cmd.to
    const phone = num(to)
    if (to.endsWith('@s.whatsapp.net') && !allowed.has(phone)) {
      const [found] = (await sock.onWhatsApp(phone)) || []
      if (!found?.exists) return out({ type: 'nowa', number: phone, id: cmd.id })
      to = found.jid || to
      if (found.lid) {
        lids.set(num(found.lid), phone)
        fs.writeFileSync('./lids.json', JSON.stringify([...lids]))
      }
    }
    let result
    try { result = await sock.sendMessage(to, { text: cmd.text }) }
    catch (e) {
      if (!/connection closed/i.test(e.message)) throw e
      await new Promise((r) => setTimeout(r, 5000))
      await online()
      result = await sock.sendMessage(to, { text: cmd.text })
    }
    sent.add(result.key.id)
    if (cmd.id) out({ type: 'sent', id: cmd.id, msg: result.key.id })
    note('sent a message')
  } catch (e) {
    if (cmd?.id) out({ type: 'sendfail', id: cmd.id, msg: e.message })
    out({ type: 'error', msg: 'send failed: ' + e.message })
  }
}
let chain = Promise.resolve()   // replies go out one by one, in order
readline.createInterface({ input: process.stdin }).on('line', (line) => {
  chain = chain.then(() => deliver(line)).catch((e) => note('send queue: ' + e.message))
}).on('close', () => process.exit(0))

start().catch((e) => { out({ type: 'error', msg: e.message }); process.exit(1) })
