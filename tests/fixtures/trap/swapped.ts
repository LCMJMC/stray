const { mkdirSync } = require('fs')
const { join } = require('path')
const one = join(require('os').tmpdir(), 'sfx-swap-one')
const two = join(require('os').tmpdir(), 'sfx-swap-two')
mkdirSync(one) // LEAK:swap-one
mkdirSync(two) // LEAK:swap-two
