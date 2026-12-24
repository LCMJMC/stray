const fs = require('fs')
const os = require('os')
const path = require('path')

exports.scratch = (label) => fs.mkdtempSync(path.join(os.tmpdir(), `sfx-dep-${label}-`))
exports.save = (label) => fs.promises.writeFile(path.join(os.tmpdir(), `sfx-dep-${label}.json`), '{}')
