import os

ep_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
with open(ep_path, 'r', encoding='utf-8') as f:
    ep = f.read()

# Target path nav
target_nav = '''            <nav className="path" aria-label="Location">
              {onBack && (
                <button type="button" className="gb back-btn" onClick={onBack} title="Back" aria-label="Back">
                  <Icon name="back" />
                </button>
              )}
              <span
                id="pw"
                role={hasWorld ? 'button' : undefined}
                tabIndex={hasWorld ? 0 : undefined}
                className={hasWorld ? 'ok' : 'no'}
                onClick={() => {
                  if (!hasWorld) return
                  const worldArt = artifacts.find(
                    (a) => a.name === 'world.xml' || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                  )
                  if (worldArt) {
                    highlightArtifactInPanel(worldArt)
                  } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                    onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                  }
                }}
                onKeyDown={(e) => {
                  if (!hasWorld) return
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    const worldArt = artifacts.find(
                      (a) => a.name === 'world.xml' || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                    )
                    if (worldArt) {
                      highlightArtifactInPanel(worldArt)
                    } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                      onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                    }
                  }
                }}
                title={hasWorld ? (worldName ? `${worldName} — View simulation world stage` : 'View simulation world stage') : 'No world yet'}
              >
                {worldName}
              </span>
              <i>/</i>
              <h1 id="ph" title={experimentTitle}>{experimentTitle}</h1>
            </nav>'''

replacement_nav = '''            <nav className="path" aria-label="Location" style={{ display: 'flex', alignItems: 'center', flexWrap: 'nowrap', minWidth: 0, overflow: 'hidden' }}>
              {onBack && (
                <button type="button" className="gb back-btn" onClick={onBack} title="Back" aria-label="Back" style={{ flexShrink: 0 }}>
                  <Icon name="back" />
                </button>
              )}
              <span
                id="pw"
                role={hasWorld ? 'button' : undefined}
                tabIndex={hasWorld ? 0 : undefined}
                className={hasWorld ? 'ok' : 'no'}
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'inline-block',
                  maxWidth: '46%',
                  flex: '0 1 auto',
                  minWidth: 0,
                }}
                onClick={() => {
                  if (!hasWorld) return
                  const worldArt = artifacts.find(
                    (a) => a.name === 'world.xml' || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                  )
                  if (worldArt) {
                    highlightArtifactInPanel(worldArt)
                  } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                    onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                  }
                }}
                onKeyDown={(e) => {
                  if (!hasWorld) return
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    const worldArt = artifacts.find(
                      (a) => a.name === 'world.xml' || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                    )
                    if (worldArt) {
                      highlightArtifactInPanel(worldArt)
                    } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                      onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                    }
                  }
                }}
                title={hasWorld ? (worldName ? `${worldName} — View simulation world stage` : 'View simulation world stage') : 'No world yet'}
              >
                {worldName}
              </span>
              <i style={{ flex: 'none', userSelect: 'none' }}>/</i>
              <h1
                id="ph"
                title={experimentTitle}
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  flex: '0 1 auto',
                  minWidth: 0,
                }}
              >
                {experimentTitle}
              </h1>
            </nav>'''

if target_nav in ep:
    ep = ep.replace(target_nav, replacement_nav)
    print("Replaced target_nav in ExperimentPage.jsx")
else:
    # Try normalizing quotes / em-dash
    print("Exact target_nav not found, trying regex/flexible replace")
    import re
    pattern = r'<nav className="path" aria-label="Location">[\s\S]*?<\/nav>'
    if re.search(pattern, ep):
        ep = re.sub(pattern, replacement_nav, ep, count=1)
        print("Replaced path nav using regex in ExperimentPage.jsx")
    else:
        print("Regex match failed for path nav")

with open(ep_path, 'w', encoding='utf-8') as f:
    f.write(ep)
print("Updated ExperimentPage.jsx")
