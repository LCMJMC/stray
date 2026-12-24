// Everything here must print the same with and without the preload. Leaves nothing behind.
const fs = require('fs')
const os = require('os')
const path = require('path')
const util = require('util')

const out = []
const say = (k, v) => out.push([k, v])
const frames = (e) => e.stack.split('\n').filter((l) => !/\(node:|at node:/.test(l))
const fail = (k, fn) => {
  try { fn(); say(k, 'no error') } catch (e) { say(k, { code: e.code, name: e.name, message: e.message, stack: frames(e) }) }
}
const names = ['mkdtempSync', 'mkdtemp', 'mkdirSync', 'mkdir', 'writeFileSync', 'writeFile', 'appendFileSync', 'appendFile',
  'openSync', 'open', 'createWriteStream', 'copyFileSync', 'copyFile', 'cpSync', 'cp', 'symlinkSync', 'symlink', 'renameSync', 'rename']
for (const n of names) say(n, [fs[n].name, fs[n].length, fs.promises[n] && [fs.promises[n].name, fs.promises[n].length]])

const missing = path.join(__dirname, 'no-such-dir', 'x')
fail('mkdtempSync', () => fs.mkdtempSync(missing))
fail('mkdirSync', () => fs.mkdirSync(missing))
fail('writeFileSync', () => fs.writeFileSync(missing, 'x'))
fail('openSync', () => fs.openSync(missing, 'w'))
fail('renameSync', () => fs.renameSync(missing, missing + '2'))
fail('copyFileSync', () => fs.copyFileSync(missing, missing + '2'))
fail('badarg', () => fs.mkdtempSync(42))
fail('nocallback', () => fs.mkdtemp(missing))
fail('nocallback2', () => fs.writeFile(missing, 'x'))

async function main() {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-clean-behave-'))
  say('mkdirSync returns', path.relative(path.toNamespacedPath(base), fs.mkdirSync(path.join(base, 'a', 'b'), { recursive: true })))
  say('mkdirSync plain', String(fs.mkdirSync(path.join(base, 'p'))))
  say('write returns', String(fs.writeFileSync(path.join(base, 'w'), 'x')))
  const s = fs.createWriteStream(path.join(base, 's'))
  say('stream', [s instanceof fs.WriteStream, s.constructor.name])
  await new Promise((done) => s.end('abc', done))
  const open = util.promisify(fs.open)
  const fd = await open(path.join(base, 'o'), 'w')
  say('promisify open', typeof fd)
  fs.closeSync(fd)
  const d = await util.promisify(fs.mkdtemp)(path.join(base, 'm-'))
  say('promisify mkdtemp', typeof d)
  await util.promisify(fs.writeFile)(path.join(base, 'pw'), 'x')
  say('cb mkdir args', await new Promise((done) => fs.mkdir(path.join(base, 'cbm'), (...a) => done(a.map(String)))))
  say('cb writeFile args', await new Promise((done) => fs.writeFile(path.join(base, 'cbw'), 'x', (...a) => done(a.map(String)))))
  await fs.promises.mkdtemp(missing).catch((e) => say('promise reject', [e.code, e.message]))
  await new Promise((done) => fs.mkdir(missing, (e) => { say('cb error', [e.code, e.message]); done() }))
  say('encoding', Buffer.isBuffer(fs.mkdtempSync(path.join(base, 'e-'), 'buffer')))
  say('url', fs.mkdirSync(require('url').pathToFileURL(path.join(base, 'u'))) === undefined)
  fs.rmSync(base, { recursive: true, force: true })
  say('preload', globalThis.SFX_USER_PRELOAD || null)
  process.stdout.write(JSON.stringify(out, null, 1))
}
main()
