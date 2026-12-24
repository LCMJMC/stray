// Args: name of a folder to make in temp/jest, or in the folder named second
const { mkdirSync } = require('fs')
const { join } = require('path')
mkdirSync(join(require('os').tmpdir(), process.argv[3] || 'jest', process.argv[2]), { recursive: true })
