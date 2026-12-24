// Starts a detached server and exits once it is listening. Args: ready-file nonce [leak]
const { spawn } = require('child_process')
const fs = require('fs')
const os = require('os')
const path = require('path')

const [ready, nonce, leak] = process.argv.slice(2)
if (leak) fs.writeFileSync(path.join(os.tmpdir(), 'sfx-surv-left'), 'x')
const child = spawn(process.execPath, [path.join(__dirname, 'server.cjs'), ready, nonce], { detached: true, stdio: 'ignore' }) // LEAK:surv-node
child.unref()
const wait = setInterval(() => { if (fs.existsSync(ready)) clearInterval(wait) }, 20)
