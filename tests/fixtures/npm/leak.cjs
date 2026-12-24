const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-npm-')) // LEAK:npm-leak
