import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

mkdtempSync(join(tmpdir(), 'sfx-worker-')) // LEAK:worker
