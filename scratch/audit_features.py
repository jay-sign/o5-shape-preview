import os
import re

files = [
    r'src\renderer\src\components\o5\ExperimentPage.jsx',
    r'src\renderer\src\components\o5\ArtifactViewer.jsx',
    r'src\renderer\src\components\o5\CollapsibleWorkLog.jsx',
    r'src\renderer\src\components\o5\DeliverableFigure.jsx',
    r'src\renderer\src\components\o5\ReferenceCard.jsx',
    r'src\renderer\src\components\o5\ReviewerAudit.jsx',
    r'src\renderer\src\components\o5\SpecMetricsGrid.jsx',
    r'src\renderer\src\components\o5\ToolIcon.jsx',
    r'src\renderer\src\components\o5\UserMessageCard.jsx',
]

base_dir = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview'

combined_jsx = {}
for f in files:
    with open(os.path.join(base_dir, f), 'r', encoding='utf-8', errors='ignore') as fp:
        combined_jsx[f] = fp.read()

all_code = '\n'.join(combined_jsx.values())

v3_features = {
    'Skeletons (phFig / skel)': ['skel', 'busy', 'phFig'],
    'Technical badge mapping (TN)': ['derive_world_prompt', 'build_mjcf', 'validate_world', 'submit_cloud_job', 'poll_cloud_job'],
    'Time settlement (settle / remove time)': ['formatDigitalTimer'],
    'Figure title click-to-highlight (hl)': ['hl', 'scrollIntoView'],
    'Fullscreen button (data-a=fs)': ['requestFullscreen'],
    'Artifact Compare menu (.cm)': ['cm', 'ch2', 'Compare with'],
    'World Viewer Preview/Source tabs': ['bodies', 'materials', 'gravity'],
    'Synced Chart-Video Cursor (svg .cur)': ['.cur', 'stroke-opacity'],
    'Slide deck keyboard arrows': ['ArrowRight', 'ArrowLeft', 'deckGo'],
    'Step comma/period keyboard nav': ['stepGo'],
    'Slash key focus': ['/'],
    'Drag resize handle (#rz)': ['rz', 'pointermove', 'setPointerCapture'],
    'File drag & drop overlay (#dz)': ['dz', 'dragenter', 'dragleave', 'Drop to attach'],
    'Suggested next prompts (.sug)': ['sug'],
    'Cloud policy popup (.cpg / .cpo / .cpb)': ['cpg', 'cpo', 'cpb', 'cpx'],
    'Dock run indicator (.run)': ['rs', 'rt', 'Working'],
    'Jump button (.jump)': ['jump', 'Jump to latest'],
    'Activity Group Counters (grpSum)': ['Tested', 'Ran', 'Read', 'Wrote', 'Made', 'catOf'],
}

print('=== FEATURE AUDIT IN REACT CODE ===')
for feat, patterns in v3_features.items():
    found = {}
    for p in patterns:
        matches = len(re.findall(re.escape(p), all_code))
        if matches > 0:
            found[p] = matches
    print(f'{feat}: {found if found else "NOT FOUND"}')
