// A dependency that exports its own function called mkdtempSync.
const fs = require('fs')
const os = require('os')
const path = require('path')

exports.mkdtempSync = (prefix) => fs.mkdtempSync(path.join(os.tmpdir(), prefix))
