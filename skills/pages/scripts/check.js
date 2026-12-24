// Returns [] when the page is clean. Run it at 390 px and 720 px wide.
{
const issues = [], hit = (p, q) => p.x < q.x + q.width && q.x < p.x + p.width && p.y < q.y + q.height && q.y < p.y + p.height;
document.querySelectorAll('[hidden]').forEach(e => e.hidden = false); // check every tab
document.querySelectorAll('svg').forEach((svg, i) => {
  const vb = svg.viewBox.baseVal, k = vb?.width ? svg.clientWidth / vb.width : 1;
  const texts = [...svg.querySelectorAll('text')].map(t => ({ s: t.textContent.slice(0, 40), b: t.getBBox(), px: parseFloat(getComputedStyle(t).fontSize) * k }));
  const shapes = [...svg.querySelectorAll('rect')].map(r => r.getBBox());
  texts.forEach(({ s, b, px }, a) => {
    if (vb?.width && (b.x < vb.x || b.y < vb.y || b.x + b.width > vb.x + vb.width || b.y + b.height > vb.y + vb.height)) issues.push(`svg ${i} "${s}": outside the drawing`);
    if (px < 13) issues.push(`svg ${i} "${s}": ${px.toFixed(1)}px`);
    const cx = b.x + b.width / 2, cy = b.y + b.height / 2;
    if (shapes.some(r => cx > r.x && cx < r.x + r.width && cy > r.y && cy < r.y + r.height && (b.x < r.x || b.x + b.width > r.x + r.width))) issues.push(`svg ${i} "${s}": wider than its shape`);
    texts.slice(a + 1).forEach(o => hit(b, o.b) && issues.push(`svg ${i} "${s}" overlaps "${o.s}"`));
  });
});
if (document.documentElement.scrollWidth > innerWidth) issues.push('page scrolls sideways');
document.querySelectorAll('.katex-error').forEach(e => issues.push(`LaTeX error: ${e.title || e.textContent.slice(0, 40)}`));
document.querySelectorAll('.katex-mathml mtext').forEach(e => e.textContent.startsWith('\\') && issues.push(`LaTeX unknown command: ${e.textContent}`));
const textNodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
for (let node; (node = textNodes.nextNode());)
  if (!node.parentElement.closest('script, style, pre, code, textarea, .katex') && /\\[([a-zA-Z]|\$\$/.test(node.textContent)) issues.push(`LaTeX not rendered: "${node.textContent.trim().slice(0, 40)}"`);
const sectionsByNumber = {}, replies = document.querySelectorAll('[data-k-reply]');
replies.forEach(e => e.hidden = true); // a reply repeats the choices
document.querySelectorAll('main > :not([hidden])').forEach((section, i) => new Set(section.innerText.match(/\d[\d.,]*\d/g)).forEach(n => !/^(19|20)\d\d$/.test(n) && n.replace(/\D/g, '').length > 2 && (sectionsByNumber[n] ??= new Set()).add(i)));
replies.forEach(e => e.hidden = false);
Object.entries(sectionsByNumber).forEach(([n, sections]) => sections.size > 1 && issues.push(`${n} appears in ${sections.size} sections`));
// Effort budget of a teaching page: its prose, without the references and the formulas.
if (/\/(self-improvement|domain-expansion)\//.test(location.pathname)) {
  const main = document.querySelector('main') || document.body, prose = main.cloneNode(true);
  prose.querySelectorAll('script, style, .katex, #references, [id^="ref-"], .refs').forEach(e => e.remove());
  const n_of_words = prose.textContent.split(/\s+/).filter(Boolean).length;
  if (n_of_words > 500) issues.push(`teaching page runs ${n_of_words} words: keep the answer and the blocks it needs (500 at most)`);
}
issues;
}
