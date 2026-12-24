// Stand-in for a transpiler with no source map: the code that runs is 4 lines lower than on disk.
const Module = require('module')
const fs = require('fs')
const path = require('path')

const file = path.join(__dirname, 'shifted.cjs')
const m = new Module(file, module)
m.filename = file
m.paths = Module._nodeModulePaths(__dirname)
m._compile('\n\n\n\n' + fs.readFileSync(file, 'utf8'), file)
