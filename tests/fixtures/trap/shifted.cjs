const fs = require('fs')
const os = require('os')
const path = require('path')
const a = path.join(os.tmpdir(), 'sfx-trap-shift-a-')
fs.mkdtempSync(a) // LEAK:trap-shift-a
const unused = 1
const unused2 = 2
const unused3 = 3
// this used to read: fs.mkdtempSync(a)
fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-trap-shift-b-')) // LEAK:trap-shift-b
const unused4 = 4
const unused5 = 5
const unused6 = 6
const unused7 = 7
