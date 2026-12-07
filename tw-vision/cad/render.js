// SVG 조립도 → PDF(A3 가로) + PNG.  사용: node cad/render.js 입력.svg 출력이름(확장자 제외)
// 한글 글꼴: 환경변수 FONT_KR_DIR 에 Noto Sans KR woff2 가 있으면 사용, 없으면 시스템 글꼴.
const {chromium} = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const [svgPath, outBase] = process.argv.slice(2);
  const svg = fs.readFileSync(svgPath, 'utf8');
  const dir = process.env.FONT_KR_DIR;
  let css = '';
  if (dir) for (const [w, f] of [[400, 'noto-sans-kr-korean-400-normal.woff2'], [700, 'noto-sans-kr-korean-700-normal.woff2'],
                                  [400, 'noto-sans-kr-latin-400-normal.woff2'], [700, 'noto-sans-kr-latin-700-normal.woff2']]) {
    const p = path.join(dir, f);
    if (fs.existsSync(p)) css += `@font-face{font-family:"Noto Sans KR";font-weight:${w};src:url(data:font/woff2;base64,${fs.readFileSync(p).toString('base64')})}`;
  }
  const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${css}@page{size:420mm 297mm;margin:0}html,body{margin:0}svg{display:block}</style></head><body>${svg}</body></html>`;
  const b = await chromium.launch();
  const p = await b.newPage({viewport: {width: 1587, height: 1123}, deviceScaleFactor: 2});
  await p.setContent(html);
  await p.evaluate(() => document.fonts.ready);
  await p.pdf({path: outBase + '.pdf', width: '420mm', height: '297mm', printBackground: true});
  await p.screenshot({path: outBase + '.png', fullPage: true});
  await b.close();
  console.log('written', outBase + '.pdf', outBase + '.png');
})();
