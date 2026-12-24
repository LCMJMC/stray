// The creating call is inside node_modules; the report must name the project line.
const { scratch, save } = require('sfx-scratch')

scratch('one') // LEAK:dep-one
async function main() {
  await save('two') // LEAK:dep-two
}
main()
