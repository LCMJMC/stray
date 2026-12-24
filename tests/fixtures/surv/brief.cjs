// A detached child that is gone well inside the grace period: not a survivor.
const { spawn } = require('child_process')
spawn(process.execPath, ['-e', 'setTimeout(() => {}, 150)'], { detached: true, stdio: 'ignore' }).unref()
