file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

target_sig = "export function ChartsArtifactViewer({ isForceStroke = false }) {"
repl_sig = "export function ChartsArtifactViewer({ isForceStroke = false, currentTime = null }) {"
assert target_sig in content, "target_sig not found"
content = content.replace(target_sig, repl_sig, 1)

target_svg_end = """              )
            })}
        </svg>"""

repl_svg_end = """              )
            })}
          {currentTime != null && (() => {
            const T = currentTime
            const ms = T < 3 ? 0 : T < 3.5 ? 8 + ((T - 3) / 0.5) * 82 : 120
            const a = T >= 3 && T < 3.5 ? 14.8 * Math.sin((Math.PI * (T - 3)) / 0.5) : 0
            const cx = X(ms)
            const cy = Y(a)
            return (
              <g className="cur">
                <line x1={cx} x2={cx} y1={TP} y2={H - B} stroke="#ece8e1" strokeOpacity="0.35" />
                <circle cx={cx} cy={cy} r="3.5" fill="#ece8e1" />
                <text className="lb" x={cx} y={TP + 8} dx="9" fill="#ece8e1">
                  {a.toFixed(1)} g
                </text>
              </g>
            )
          })()}
        </svg>"""

assert target_svg_end in content, "target_svg_end not found"
content = content.replace(target_svg_end, repl_svg_end, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully added synced cursor to ChartsArtifactViewer!")
