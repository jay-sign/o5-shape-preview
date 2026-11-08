with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    text = f.read()

pos = text.find('function MediaThumb')
print(text[pos+1000:pos+2200])
