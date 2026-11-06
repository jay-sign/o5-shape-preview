path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

target = """                <button
                  type="button"
                  className={`send ${
                    isStopMode
                      ? `is-stop ${isCancelling ? 'is-stopping' : ''}`
                      : hasInput
                        ? 'active'
                        : 'idle'
                  }`}
                  onClick={handleActionButtonClick}
                  disabled={!isStopMode && !hasInput}
                  aria-label={isStopMode ? (isCancelling ? 'Stopping execution' : 'Stop execution') : 'Send'}
                  title={isStopMode ? (isCancelling ? 'Stopping...' : 'Stop execution') : 'Send'}
                >
                  {isStopMode ? (
                    <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor">
                      <rect x="5" y="5" width="14" height="14" rx="2.5" />
                    </svg>
                  ) : (
                    <Icon name="up" />
                  )}
                </button>"""

replacement = """                <button
                  type="button"
                  className={`send ${
                    isStopMode
                      ? `stop is-stop ${isCancelling ? 'is-stopping' : ''}`
                      : hasInput
                        ? 'active'
                        : 'idle'
                  }`}
                  onClick={handleActionButtonClick}
                  disabled={!isStopMode && !hasInput}
                  aria-label={isStopMode ? (isCancelling ? 'Stopping execution' : 'Stop execution') : 'Send'}
                  title={isStopMode ? (isCancelling ? 'Stopping...' : 'Stop execution') : 'Send'}
                >
                  {isStopMode ? (
                    <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
                      <rect width="12" height="12" rx="2.6" />
                    </svg>
                  ) : (
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <line x1="12" y1="19" x2="12" y2="5" />
                      <polyline points="5 12 12 5 19 12" />
                    </svg>
                  )}
                </button>"""

assert target in content, "Target not found in ExperimentPage.jsx"
new_content = content.replace(target, replacement)
with open(path, 'w', encoding='utf-8', newline='') as f:
    f.write(new_content)
print("Successfully replaced in ExperimentPage.jsx")
