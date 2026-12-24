// TypeScript run directly by Node (type stripping).
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

interface Options {
  label: string
  keep?: boolean
}

type Maker = (options: Options) => string

const make: Maker = ({ label }: Options): string =>
  mkdtempSync(join(tmpdir(), `sfx-native-${label}-`)) // LEAK:native-mkdtemp

make({ label: 'ts' })
writeFileSync(join(tmpdir(), 'sfx-native-write.txt'), 'x' as string) // LEAK:native-write
