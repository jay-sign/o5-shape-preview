file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

target_live = "              {/* Live Streaming AI Text */}"
skel_block = """              {/* In-Flight Skeleton Figure Placeholder matching v3 phFig */}
              {isRunning && !isLocallyStopped && activeStep && (() => {
                const tool = activeStep.tool || ''
                let skelInfo = null
                if (/generate_world|cube:plus|build_mjcf|blend_to_mujoco/.test(tool)) {
                  const hasWorldDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (b.artifact?.name === 'world.xml' || b.artifact?.type === 'world'))
                  if (!hasWorldDeliverable) {
                    skelInfo = {
                      title: worldName !== 'No world yet' ? worldName : 'World simulation stage',
                      type: 'model',
                    }
                  }
                } else if (/make_video_from_images|record|video/.test(tool)) {
                  const hasVidDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (b.artifact?.type === 'video' || b.artifact?.name?.endsWith('.mp4')))
                  if (!hasVidDeliverable) {
                    skelInfo = {
                      title: 'Simulation drop test',
                      type: 'video',
                    }
                  }
                } else if (/make_line_chart|make_scatter_chart|make_comparison_chart|plot/.test(tool)) {
                  const hasPlotDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (b.artifact?.name?.includes('curves') || b.artifact?.name?.includes('force') || b.artifact?.name?.endsWith('.png')))
                  if (!hasPlotDeliverable) {
                    skelInfo = {
                      title: 'Telemetry curve',
                      type: 'chart',
                    }
                  }
                } else if (/cube:down|export_model/.test(tool)) {
                  const hasGlbDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && b.artifact?.name?.endsWith('.glb'))
                  if (!hasGlbDeliverable) {
                    skelInfo = {
                      title: '3D candidate model',
                      type: 'model',
                    }
                  }
                }

                if (!skelInfo) return null

                return (
                  <figure className="m filled" key="inflight-skel" style={{ marginBottom: 24 }}>
                    <div className="med skel">
                      {skelInfo.type === 'video' ? (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M296 150l60 30-60 30z" fill="none" stroke="#33312e" strokeWidth="2" strokeLinejoin="round" />
                        </svg>
                      ) : skelInfo.type === 'chart' ? (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M50 24v296h570" fill="none" stroke="#2a2927" strokeWidth="1.5" />
                          <path d="M50 300c90 0 120-210 200-210s100 210 200 210h170" fill="none" stroke="#262523" strokeWidth="2" strokeDasharray="4 6" />
                        </svg>
                      ) : (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M320 80l90 50v100l-90 50-90-50V130z" fill="none" stroke="#33312e" strokeWidth="2" />
                          <path d="M230 130l90 50 90-50M320 180v100" stroke="#262523" strokeWidth="2" fill="none" />
                        </svg>
                      )}
                    </div>
                    <figcaption>
                      <b>{skelInfo.title}</b>
                      <span className="busy">Rendering…</span>
                    </figcaption>
                  </figure>
                )
              })()}

              {/* Live Streaming AI Text */}"""

assert target_live in content, "target_live not found"
content = content.replace(target_live, skel_block, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully added in-flight skeleton figure to ExperimentPage.jsx!")
