// Callback-style fs leaks.
const fs = require('fs')
const os = require('os')
const path = require('path')
const util = require('util')

const at = (name) => path.join(os.tmpdir(), name)
const must = (e) => { if (e) throw e }

fs.mkdtemp(at('sfx-cb-mkdtemp-'), must) // LEAK:cb-mkdtemp
fs.mkdir(at('sfx-cb-mkdir'), must) // LEAK:cb-mkdir
fs.writeFile(at('sfx-cb-write.txt'), 'x', must) // LEAK:cb-write
fs.appendFile(at('sfx-cb-append.log'), 'x', must) // LEAK:cb-append
fs.open(at('sfx-cb-open.bin'), 'w', (e, fd) => { must(e); fs.closeSync(fd) }) // LEAK:cb-open
fs.copyFile(__filename, at('sfx-cb-copy.txt'), must) // LEAK:cb-copy
setTimeout(() => {
  fs.mkdtemp(at('sfx-cb-timer-'), must) // LEAK:cb-timer
}, 10)
const mkdtempAsync = util.promisify(fs.mkdtemp)
mkdtempAsync(at('sfx-cb-promisify-')).then(() => {}) // LEAK:cb-promisify
