#!/usr/bin/env node
// web/ 의 앱을 HTML 한 파일로 합친다 (휴대폰 브라우저용 대체본)
const fs = require('fs'), path = require('path');
const W = path.resolve(__dirname, '..', 'web');
let html = fs.readFileSync(path.join(W, 'index.html'), 'utf8');
const icon = 'data:image/png;base64,' + fs.readFileSync(path.join(W, 'icon-48.png')).toString('base64');
const inline = f => '<script>\n' + fs.readFileSync(path.join(W, f), 'utf8').replace(/<\/script/gi, '<\\/script') + '\n</script>';
html = html.replace('href="icon-48.png"', 'href="' + icon + '"')
  .replace('<script src="questions.js"></script>', () => inline('questions.js'))
  .replace('<script src="app.js"></script>', () => inline('app.js'));
const out = path.resolve(__dirname, '..', '..', 'coupang-quiz-1000.html');
fs.writeFileSync(out, html);
console.log(out, (html.length / 1024).toFixed(0) + 'KB');
