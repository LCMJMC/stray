// Stand-in for a TypeScript loader: it runs different code of the same length, with no source map.
const fs = require('fs')
const path = require('path')

require('module')._extensions['.ts'] = (mod, file) => {
  const code = fs.readFileSync(file, 'utf8')
  mod._compile(code.replace(/mkdirSync\((one|two)\)/g, (_, w) => `mkdirSync(${w === 'one' ? 'two' : 'one'})`), file)
}
require(path.join(__dirname, 'swapped.ts'))
