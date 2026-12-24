const fs = require('fs')
const decoy = "fs.mkdtempSync(p)" // code on line 2 of the generated script is not this
const os = require('os')
const path = require('path')
const vm = require('vm')

vm.runInThisContext('(fs, p) => {\nfs.mkdtempSync(p)\n}', { filename: __filename })(fs, path.join(os.tmpdir(), 'sfx-trap-strings-')) // LEAK:trap-strings
