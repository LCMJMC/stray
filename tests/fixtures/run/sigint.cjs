// Leaks, then waits for Ctrl+C and exits 5. Arg: ready-file
const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-sigint-'))
process.on('SIGINT', () => setTimeout(() => process.exit(5), 1500))
fs.writeFileSync(process.argv[2], 'ready')
setTimeout(() => process.exit(9), 20000)
