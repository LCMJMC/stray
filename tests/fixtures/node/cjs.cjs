// Plain CommonJS leaks.
const fs = require('fs')
const os = require('os')
const path = require('path')
const { mkdtempSync } = require('node:fs')

const tmp = os.tmpdir()
const at = (name) => path.join(tmp, name)

mkdtempSync(path.join(tmp, 'sfx-cjs-destructured-')) // LEAK:cjs-destructured
fs.mkdtempSync(`${tmp}/sfx-cjs-template-`) // LEAK:cjs-template
fs.mkdirSync(at('sfx-cjs-mkdir')) // LEAK:cjs-mkdir
fs.writeFileSync(at('sfx-cjs-write.txt'), 'x') // LEAK:cjs-write
fs.appendFileSync(at('sfx-cjs-append.log'), 'x\n') // LEAK:cjs-append
fs.closeSync(fs.openSync(at('sfx-cjs-open.bin'), 'w')) // LEAK:cjs-open
fs.createWriteStream(at('sfx-cjs-stream.dat')).end('data') // LEAK:cjs-stream
fs.copyFileSync(__filename, at('sfx-cjs-copy.txt')) // LEAK:cjs-copy
fs.cpSync(path.join(__dirname, '..', 'data'), at('sfx-cjs-cp'), { recursive: true }) // LEAK:cjs-cp
fs.symlinkSync(__dirname, at('sfx-cjs-junction'), 'junction') // LEAK:cjs-junction
fs.mkdirSync(at('sfx-cjs-deep/a/b'), { recursive: true }) // LEAK:cjs-deep
fs.mkdtempSync( // LEAK:cjs-multiline
  path.join(tmp, 'sfx-cjs-multiline-'),
)

// deleted and created again: the second line is the creator
fs.mkdirSync(at('sfx-cjs-again'))
fs.rmSync(at('sfx-cjs-again'), { recursive: true })
fs.mkdirSync(at('sfx-cjs-again')) // LEAK:cjs-again

// later writes to or inside an existing entry must not steal the attribution
const owned = fs.mkdtempSync(at('sfx-cjs-owner-')) // LEAK:cjs-owner
fs.writeFileSync(path.join(owned, 'inner.txt'), 'x')
fs.mkdirSync(owned, { recursive: true })
fs.appendFileSync(at('sfx-cjs-append.log'), 'second\n')
fs.writeFileSync(at('sfx-cjs-write.txt'), 'again')
