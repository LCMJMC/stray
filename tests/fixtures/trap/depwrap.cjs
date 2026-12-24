const { mkdtempSync } = require('sfx-mkdtemp')

mkdtempSync('sfx-trap-depwrap-') // LEAK:trap-depwrap
