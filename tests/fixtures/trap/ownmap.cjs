// A source map that points into this same file, at a line that never runs.
const { mkdirSync } = require('fs')
const { join } = require('path')
const dir = join(require('os').tmpdir(), 'sfx-ownmap')
if (dir) {
  mkdirSync(dir) // LEAK:ownmap
} else {
  mkdirSync(dir)
}
//# sourceMappingURL=data:application/json;base64,eyJ2ZXJzaW9uIjogMywgImZpbGUiOiAib3dubWFwLmNqcyIsICJzb3VyY2VzIjogWyJvd25tYXAuY2pzIl0sICJuYW1lcyI6IFtdLCAibWFwcGluZ3MiOiAiOzs7OztFQU9FIn0=
