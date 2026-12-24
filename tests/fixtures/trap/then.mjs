// A call handed to a promise runs while another line is only waiting.
import fsp from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const run = async () => {
  const one = fsp.realpath(tmpdir()).then((t) => join(t, 'sfx-then-one-')).then(fsp.mkdtemp) // LEAK:then-one
  await fsp.mkdtemp((await one).replace(/sfx-then-one-.*/, 'sfx-then-two-')) // LEAK:then-two
}
await run()
