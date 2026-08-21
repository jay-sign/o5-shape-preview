# Third-Party Tools

This folder contains external binary tools used by `code_search.py`.

## Tools

| Tool | File | Purpose |
|------|------|---------|
| **ripgrep** | `rg.exe` | Fast text/regex search (10-100x faster than Python) |
| **ast-grep** | `sg.exe` | Structural code pattern matching |

## Download Links

### ripgrep
- **GitHub**: https://github.com/BurntSushi/ripgrep/releases/latest
- **Direct download**: `ripgrep-*-x86_64-pc-windows-msvc.zip`
- Extract `rg.exe` and place here

### ast-grep
- **GitHub**: https://github.com/ast-grep/ast-grep/releases/latest
- **Direct download**: `sg-x86_64-pc-windows-msvc.zip`
- Extract `sg.exe` and place here

## Notes

- These tools are **optional** - `code_search.py` works without them using Python fallback
- Having them installed provides **10-100x speed improvement** for large codebases
- The `ast-grep.exe` file is the same as `sg.exe` (sg is the CLI binary name)
