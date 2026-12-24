const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdtemp(path.join(os.tmpdir(), 'sfx-ex-callback-'), () => {}) // LEAK:ex-callback
fs.promises.mkdtemp(path.join(os.tmpdir(), 'sfx-ex-fsp-')) // LEAK:ex-fsp
module.exports = () => fs.mkdtempSync(require('path').join(require('os').tmpdir(), 'sfx-ex-inline-')) // LEAK:ex-inline
