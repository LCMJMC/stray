const fs = require('fs')
const os = require('os')
const path = require('path')

function mkdtempForTest(label) {
  const prefix = path.join(os.tmpdir(), `sfx-trap-wrap-${label}-`)
  return fs.mkdtempSync(prefix) // LEAK:trap-wrap
}
mkdtempForTest('a') // calls fs.mkdtempSync inside
mkdtempForTest('b')
