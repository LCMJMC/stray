// Names that must never crash the report.
const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdirSync(path.join(os.tmpdir(), 'sfx-odd-\u00e9 \u2603 [x] & %TEMP% (1)')) // LEAK:odd-unicode
fs.writeFileSync(path.join(os.tmpdir(), "sfx-odd-'quoted';$(x)^!.txt"), 'x') // LEAK:odd-meta
