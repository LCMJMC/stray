// One shared helper, three callers.
const scratch = require('./scratch-helper.cjs')

scratch('one') // CALL:helper-one
scratch('two') // CALL:helper-two
function setup() {
  scratch('three') // CALL:helper-three
}
setup()
