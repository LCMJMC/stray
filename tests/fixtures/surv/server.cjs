// A dev-server stand-in. Exits by itself after 2 minutes in case nothing stops it.
const fs = require('fs')
const net = require('net')

const ready = process.argv[2]
const server = net.createServer().listen(0, '127.0.0.1', () => {
  fs.writeFileSync(ready + '.part', JSON.stringify({ pid: process.pid, port: server.address().port }))
  fs.renameSync(ready + '.part', ready)
})
setTimeout(() => process.exit(0), 120000)
