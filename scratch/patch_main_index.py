import pathlib

path = pathlib.Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\main\index.js")
raw = path.read_text(encoding="utf-8")
crlf = "\r\n" in raw
sep = "\r\n" if crlf else "\n"

old_block = '''    contents.on('did-fail-load', (_e, errorCode, errorDescription, validatedURL) => {
      console.error(`[Child WebContents ${contents.id} FAIL LOAD] ${validatedURL}: ${errorDescription} (${errorCode})`)
    })'''

new_block = '''    contents.on('did-fail-load', (_e, errorCode, errorDescription, validatedURL) => {
      console.error(`[Child WebContents ${contents.id} FAIL LOAD] ${validatedURL}: ${errorDescription} (${errorCode})`)
      if (
        validatedURL &&
        (validatedURL.includes('127.0.0.1') || validatedURL.includes('localhost')) &&
        [-15, -102, -101, -105].includes(errorCode)
      ) {
        setTimeout(() => {
          if (!contents.isDestroyed()) {
            console.log(`[Child WebContents ${contents.id}] Retrying connection to ${validatedURL}...`)
            contents.loadURL(validatedURL).catch(() => {})
          }
        }, 400)
      }
    })'''

norm_old = sep.join(old_block.splitlines())
norm_new = sep.join(new_block.splitlines())

assert norm_old in raw, "did-fail-load block not found in src/main/index.js"
raw = raw.replace(norm_old, norm_new, 1)
path.write_text(raw, encoding="utf-8")
print("Successfully patched src/main/index.js!")
