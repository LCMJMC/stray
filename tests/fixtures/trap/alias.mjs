import { mkdtempSync as mk, writeFileSync as put } from 'node:fs'
// mkdtempSync(prefix) and writeFileSync(file) are only ever called through other names here
import fs from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const make = fs.mkdtempSync
mk(join(tmpdir(), 'sfx-trap-alias-')) // LEAK:trap-alias
make(join(tmpdir(), 'sfx-trap-alias2-')) // LEAK:trap-alias2
put(join(tmpdir(), 'sfx-trap-alias3'), 'x') // LEAK:trap-alias3
