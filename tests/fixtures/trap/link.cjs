// Both names of a hard link have the same file id.
const { execSync } = require('child_process')
const fs = require('fs')
const os = require('os')
const path = require('path')
const at = (name) => path.join(os.tmpdir(), name)

execSync(`echo hi> "${at('sfx-link-old')}"`) // LEAK:link-old
fs.linkSync(at('sfx-link-old'), at('sfx-link-new')) // LEAK:link-new
