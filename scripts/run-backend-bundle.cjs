const { existsSync } = require('node:fs')
const { join } = require('node:path')
const { spawnSync } = require('node:child_process')

const root = join(__dirname, '..')
const python = process.platform === 'win32'
  ? join(root, '.venv', 'Scripts', 'python.exe')
  : join(root, '.venv', 'bin', 'python')
const builder = join(root, 'build_backend.py')

if (!existsSync(python)) {
  const expectedPath = process.platform === 'win32'
    ? '.venv\\Scripts\\python.exe'
    : '.venv/bin/python'
  console.error(`Backend bundle requires the project virtual environment at ${expectedPath}.`)
  process.exit(1)
}

const result = spawnSync(python, [builder], { cwd: root, stdio: 'inherit' })
if (result.error) {
  console.error(`Could not run the backend bundle builder: ${result.error.message}`)
  process.exit(1)
}
process.exit(result.status ?? 1)
