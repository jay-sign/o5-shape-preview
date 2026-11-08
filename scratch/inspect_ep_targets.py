with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    code = f.read()

# Check world.xml in getArtifactInfo
print("Check getArtifactInfo target:")
pos = code.find('export function getArtifactInfo(name = \'\') {')
print(code[pos:pos+300])
