const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')

// Mach-O 32/64 little-endian / big-endian + universal fat binary magic values
const MACHO_MAGICS = new Set([0xfeedface, 0xcefaedfe, 0xfeedfacf, 0xcffaedfe, 0xbebafeca])

function isMachOFile(filePath) {
  let fd
  try {
    const st = fs.lstatSync(filePath)
    if (!st.isFile() || st.isSymbolicLink() || st.size < 8) return false
    fd = fs.openSync(filePath, 'r')
    const buf = Buffer.alloc(8)
    const readBytes = fs.readSync(fd, buf, 0, 8, 0)
    if (readBytes < 8) return false
    const magic = buf.readUInt32BE(0)
    if (MACHO_MAGICS.has(magic)) return true
    if (magic === 0xcafebabe) {
      // Distinguish Mach-O universal fat binaries (small architecture count) from Java .class files
      const nfatArch = buf.readUInt32BE(4)
      return nfatArch >= 1 && nfatArch <= 20
    }
    return false
  } catch {
    return false
  } finally {
    if (fd !== undefined) {
      try {
        fs.closeSync(fd)
      } catch {
        // ignore
      }
    }
  }
}

function collectSignTargets(rootDir) {
  const files = []
  const bundles = []

  function walk(dir) {
    let entries
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true })
    } catch {
      return
    }
    for (const entry of entries) {
      if (entry.isSymbolicLink()) continue
      const fullPath = path.join(dir, entry.name)
      if (entry.isDirectory()) {
        walk(fullPath)
        if (entry.name.endsWith('.framework') || entry.name.endsWith('.app')) {
          bundles.push(fullPath)
        }
      } else if (entry.isFile() && isMachOFile(fullPath)) {
        files.push(fullPath)
      }
    }
  }

  walk(rootDir)
  // Sign deeper paths before shallower paths so inner binaries/helpers are sealed first
  const byDepthDesc = (a, b) => b.split(path.sep).length - a.split(path.sep).length
  files.sort(byDepthDesc)
  bundles.sort(byDepthDesc)
  return { files, bundles }
}

function adhocSign(targetPath) {
  try {
    execFileSync('codesign', ['--force', '--sign', '-', targetPath], { stdio: 'pipe' })
  } catch (err) {
    const detail = err.stderr ? err.stderr.toString('utf8').trim() : err.message
    throw new Error(`[afterPack] codesign failed for ${targetPath}: ${detail}`)
  }
}

exports.default = async function afterPack(context) {
  if (context.electronPlatformName !== 'darwin') {
    return
  }
  // If Apple Developer signing credentials are provided, let electron-builder handle full signing & notarization.
  if (process.env.CSC_LINK || process.env.CSC_NAME) {
    console.log('[afterPack] Signing certificate configured; skipping ad-hoc signing.')
    return
  }

  const appPath = path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.app`)
  if (!fs.existsSync(appPath)) {
    throw new Error(`[afterPack] App bundle not found: ${appPath}`)
  }

  const contentsDir = path.join(appPath, 'Contents')
  const backendDir = path.join(contentsDir, 'Resources', 'backend')
  const frameworksDir = path.join(contentsDir, 'Frameworks')
  const macosDir = path.join(contentsDir, 'MacOS')

  let signedCount = 0
  if (fs.existsSync(backendDir)) {
    const { files, bundles } = collectSignTargets(backendDir)
    for (const target of [...files, ...bundles]) {
      adhocSign(target)
      signedCount += 1
    }
  }

  if (fs.existsSync(frameworksDir)) {
    const { files, bundles } = collectSignTargets(frameworksDir)
    for (const target of [...files, ...bundles]) {
      adhocSign(target)
      signedCount += 1
    }
  }

  if (fs.existsSync(macosDir)) {
    for (const entry of fs.readdirSync(macosDir, { withFileTypes: true })) {
      if (entry.isSymbolicLink() || !entry.isFile()) continue
      const fullPath = path.join(macosDir, entry.name)
      if (isMachOFile(fullPath)) {
        adhocSign(fullPath)
        signedCount += 1
      }
    }
  }

  adhocSign(appPath)
  signedCount += 1
  execFileSync('codesign', ['--verify', '--verbose=1', appPath], { stdio: 'inherit' })
  console.log(`[afterPack] Ad-hoc signed macOS bundle (${signedCount} Mach-O/bundle targets verified).`)
}
