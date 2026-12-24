// generated code claims to be this file; line 2 of it is not line 2 of the file
// fs.mkdtempSync(p)
const fs = require('fs')
const os = require('os')
const path = require('path')
const vm = require('vm')

vm.runInThisContext('(fs, p) => {\nfs.mkdtempSync(p)\n}', { filename: __filename })(fs, path.join(os.tmpdir(), 'sfx-trap-vm-')) // LEAK:trap-vm
