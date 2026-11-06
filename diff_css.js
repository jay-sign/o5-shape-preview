const fs = require('fs');

const refHtml = fs.readFileSync('c:/Users/91907/Desktop/o5 Shape/experiments/o5-shape-preview/o5 Shape v2.html', 'utf8');
const expCss = fs.readFileSync('c:/Users/91907/Desktop/o5 Shape/experiments/o5-shape-preview/src/renderer/src/components/o5/experiment-page.css', 'utf8');

const style = refHtml.match(/<style>([\s\S]*?)<\/style>/)[1];

console.log('Ref style lines:', style.split('\n').length);
console.log('Exp CSS lines:', expCss.split('\n').length);

// Let's check differences in root and font definitions
console.log('--- Root in ref ---');
console.log(style.slice(0, 450));
