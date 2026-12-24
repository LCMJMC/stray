// createWriteStream calls that open a file without making it.
const fs = require('fs')
const os = require('os')
const path = require('path')
const at = (name) => path.join(os.tmpdir(), name)

async function main () {
  const log = at('sfx-stream-log')
  fs.writeFileSync(log, 'x')
  const s = fs.createWriteStream(log, { flags: 'a' })
  await new Promise((resolve) => s.end('x', resolve))
  fs.rmSync(log)
  await (await fs.promises.open(log, 'w')).close() // LEAK:stream-log

  const twice = at('sfx-stream-twice')
  const a = fs.createWriteStream(twice, { flags: 'wx' }) // LEAK:stream-twice
  // Both streams exist before either opens. The second open waits, so the first always wins.
  const late = { ...fs, open: (...args) => a.once('open', () => fs.open(...args)) }
  const b = fs.createWriteStream(twice, { flags: 'wx', fs: late })
  b.on('error', () => {})
  a.once('open', () => a.end())
}
main()
