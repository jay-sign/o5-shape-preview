const fs = require('fs');
const path = require('path');

const CRED_DIR = path.join(__dirname, '..', 'credentials');
const OUT_FILE = path.join(__dirname, '..', 'src', 'credentials_data.json');

const data = {
  antigravity: [],
  'gemini-cli': [],
  codex: []
};

for (const provider of Object.keys(data)) {
  const providerDir = path.join(CRED_DIR, provider);
  if (fs.existsSync(providerDir)) {
    const files = fs.readdirSync(providerDir).filter(f => f.endsWith('.json'));
    for (const file of files) {
      try {
        const content = JSON.parse(fs.readFileSync(path.join(providerDir, file), 'utf8'));
        content._filename = file;
        content.email = content.email || file.replace('.json', '');
        data[provider].push(content);
      } catch (err) {
        console.warn(`[Sync] Failed to read ${provider}/${file}:`, err.message);
      }
    }
  }
}

fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
fs.writeFileSync(OUT_FILE, JSON.stringify(data, null, 2), 'utf8');

console.log(`[Sync] Successfully synced credentials:`);
console.log(`  - antigravity: ${data.antigravity.length} accounts`);
console.log(`  - gemini-cli:  ${data['gemini-cli'].length} accounts`);
console.log(`  - codex:       ${data.codex.length} accounts`);
console.log(`  -> Written to ${OUT_FILE}`);
