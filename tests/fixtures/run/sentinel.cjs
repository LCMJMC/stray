// Junctions that point out of the temp folder. Arg: the folder outside that must survive --clean.
const fs = require('fs')
const os = require('os')
const path = require('path')

const outside = process.argv[2]
const at = (name) => path.join(os.tmpdir(), name)
fs.symlinkSync(outside, at('sfx-sent-junction'), 'junction') // LEAK:sent-junction
const dir = fs.mkdtempSync(at('sfx-sent-dir-')) // LEAK:sent-dir
fs.mkdirSync(path.join(dir, 'deep'))
fs.symlinkSync(outside, path.join(dir, 'deep', 'nested'), 'junction')
fs.writeFileSync(path.join(dir, 'readonly'), 'x')
fs.chmodSync(path.join(dir, 'readonly'), 0o444)
fs.linkSync(path.join(outside, 'ro.txt'), path.join(dir, 'hard-link'))
