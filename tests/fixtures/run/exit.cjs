// Args: exit-code|throw [leak]
const fs = require('fs')
const os = require('os')
const path = require('path')

const [code, leak] = process.argv.slice(2)
if (leak) fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-exit-'))
if (code === 'throw') throw new Error('sfx crash')
process.exit(Number(code))
