const { tmpdir } = require('os'); const fs = require('fs')
fs.mkdtempSync(tmpdir() + '/sfx-stale-new-')
fs.mkdtempSync(tmpdir() + '/sfx-stale-one-') // LEAK:stale-one
fs.mkdtempSync(tmpdir() + '/sfx-stale-two-') // LEAK:stale-two
