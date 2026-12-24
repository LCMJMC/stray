import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

export const make = () => fs.mkdtempSync(path.join(os.tmpdir(), 'sfx-ex-esm-')) // LEAK:ex-esm
export const disposable = () => fs.mkdtempDisposableSync(path.join(os.tmpdir(), 'sfx-ex-disp-')) // LEAK:ex-disp
