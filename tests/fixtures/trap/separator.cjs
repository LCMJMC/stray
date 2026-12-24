const fs = require('fs'), os = require('os'), path = require('path') // a // b
const at = (name) => path.join(os.tmpdir(), name)
fs.mkdtempSync(at('sfx-ls-one-')) // LEAK:ls-one
fs.mkdtempSync(at('sfx-ls-two-')) // LEAK:ls-two
