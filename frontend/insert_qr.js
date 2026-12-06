const fs = require('fs');
const content = fs.readFileSync('app.js', 'utf8');
const idx = content.indexOf('if ("serviceWorker" in navigator) {');
if (idx >= 0) {
  const insert = fs.readFileSync('qr_login_insert.txt', 'utf8');
  const newContent = content.substring(0, idx) + insert + '\r\n' + content.substring(idx);
  fs.writeFileSync('app.js', newContent, 'utf8');
  console.log('Done - inserted at', idx);
} else {
  console.log('Pattern not found');
}