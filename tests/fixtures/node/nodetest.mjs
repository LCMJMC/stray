import test from 'node:test'
import { mkdtempSync } from 'node:fs'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

test('sync leak', () => {
  mkdtempSync(join(tmpdir(), 'sfx-nodetest-sync-')) // LEAK:nodetest-sync
})

test('async leak', async () => {
  await mkdtemp(join(tmpdir(), 'sfx-nodetest-async-')) // LEAK:nodetest-async
})
