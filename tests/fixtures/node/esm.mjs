// ES module leaks through named, default and namespace imports.
import { mkdtempSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs'
import fs from 'fs'
import * as nfs from 'node:fs'
import { tmpdir } from 'os'
import { join } from 'path'

const tmp = tmpdir()
mkdtempSync(join(tmp, 'sfx-esm-named-')) // LEAK:esm-named
writeFileSync(join(tmp, 'sfx-esm-write.txt'), 'x') // LEAK:esm-write
mkdirSync(join(tmp, 'sfx-esm-mkdir')) // LEAK:esm-mkdir
fs.mkdtempSync(join(tmp, 'sfx-esm-default-')) // LEAK:esm-default
nfs.mkdtempSync(join(tmp, 'sfx-esm-namespace-')) // LEAK:esm-namespace
copyFileSync(import.meta.filename, join(tmp, 'sfx-esm-copy.txt')) // LEAK:esm-copy
