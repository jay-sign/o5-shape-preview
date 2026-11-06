const fs = require('fs');
const refHtml = fs.readFileSync('c:/Users/91907/Desktop/o5 Shape/experiments/o5-shape-preview/o5 Shape v2.html', 'utf8');

const style = refHtml.match(/<style>([\s\S]*?)<\/style>/)[1];

const rules = style.split('}');
const targets = ['.panel', '.pl', '.f', '.tb', '.ph2', '.gl', '.sz', '.f b', '.f span', '.f.fr'];

targets.forEach(t => {
  console.log(`\n=== TARGET: ${t} ===`);
  rules.forEach(r => {
    const parts = r.split('{');
    if (parts.length === 2) {
      const sel = parts[0].trim();
      const body = parts[1].trim();
      if (sel.includes(t)) {
        console.log(`${sel} { ${body} }`);
      }
    }
  });
});
