// fs/promises leaks, including calls made after an await.
import { mkdtemp, mkdtempDisposable, mkdir, writeFile, appendFile, open, copyFile, cp, symlink } from 'node:fs/promises'
import fs from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const at = (name) => join(tmpdir(), name)

async function main() {
  await mkdtemp(at('sfx-pr-named-')) // LEAK:pr-named
  await fs.promises.mkdtemp(at('sfx-pr-fspromises-')) // LEAK:pr-fspromises
  await mkdir(at('sfx-pr-mkdir')) // LEAK:pr-mkdir
  await writeFile(at('sfx-pr-write.txt'), 'x') // LEAK:pr-write
  await appendFile(at('sfx-pr-append.log'), 'x') // LEAK:pr-append
  const handle = await open(at('sfx-pr-open.bin'), 'w') // LEAK:pr-open
  await handle.close()
  await copyFile(import.meta.filename, at('sfx-pr-copy.txt')) // LEAK:pr-copy
  await cp(join(import.meta.dirname, '..', 'data'), at('sfx-pr-cp'), { recursive: true }) // LEAK:pr-cp
  await symlink(import.meta.dirname, at('sfx-pr-junction'), 'junction') // LEAK:pr-junction
  await mkdtempDisposable(at('sfx-pr-disposable-')) // LEAK:pr-disposable
  await Promise.all(['a', 'b'].map((n) => mkdtemp(at(`sfx-pr-all-${n}-`)))) // LEAK:pr-all
}
await main()
