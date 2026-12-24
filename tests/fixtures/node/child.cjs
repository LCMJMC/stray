// Leaks happen in child processes, one started directly and one through a shell.
const { spawnSync, execSync } = require('child_process')
const path = require('path')

const body = path.join(__dirname, 'child-body.cjs')
spawnSync(process.execPath, [body, 'spawned'], { stdio: 'inherit' })
execSync(`node "${body}" shelled`, { stdio: 'inherit' })
