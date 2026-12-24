// Copies stdin to stdout with awkward bytes around it, and leaks so there is a report.
const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-bytes-'))
process.stdout.write(Buffer.from([0, 255, 254, 13, 10, 10, 27, 91, 51, 49, 109, 195, 40]))
process.stdout.write(fs.readFileSync(0))
process.stdout.write('tail without newline')
