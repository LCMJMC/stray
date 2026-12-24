const fs = require('fs')
const os = require('os')
const path = require('path')

module.exports = (name) => fs.mkdtempSync(path.join(os.tmpdir(), `sfx-helper-${name}-`)) // LEAK:helper
