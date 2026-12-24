const fs = require('fs')
const os = require('os')
const path = require('path')

fs.mkdtempSync(path.join(os.tmpdir(), `sfx-child-${process.argv[2]}-`)) // LEAK:child
