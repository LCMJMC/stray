// decoys sit on the line numbers that eval'd code reports
// line 2
// fs.mkdtempSync(path.join(os.tmpdir(), 'decoy-'))
// fs.mkdirSync(p)
const fs = require('fs')
const os = require('os')
const path = require('path')

eval("\n\nfs.mkdtempSync(path.join(os.tmpdir(), 'sfx-trap-eval-'))") // LEAK:trap-eval
new Function('fs', 'p', '\nfs.mkdirSync(p)')(fs, path.join(os.tmpdir(), 'sfx-trap-fn')) // LEAK:trap-fn
