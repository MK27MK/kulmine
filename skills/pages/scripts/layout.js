// Spacing, alignment, type and contrast findings for the visible elements under a selector (globalThis.uiRoot, default body).
// Returns [] when clean, and defines uiLayout(selector) to run it again. Mark a deliberate exception with
// data-ui-ignore="<rule> ..." on the element or an ancestor, and a comment with the reason.
// Run it at 390, 720 and 1280 px, in each state: rest, open, empty, full, error, loading, long text. When the Browser pane
// drops the emulated width, use a same-origin iframe of that width.
globalThis.uiLayout = (selector = 'body') => {
const root = document.querySelector(selector);
const findingsByRule = {};
const ignores = (el, rule) => { for (let node = el; node; node = node.parentElement) if (node.dataset?.uiIgnore?.split(/\s+/).includes(rule)) return true; return false; };
const report = (rule, el, text) => { if (!el || !ignores(el, rule)) (findingsByRule[rule] ??= []).push(`${rule}: ${text}`); };
const round = n => Math.round(n * 10) / 10;
const px = v => parseFloat(v) || 0;
const label = el => {
  const classes = [...el.classList].slice(0, 2).map(c => '.' + c).join('');
  const text = (el.value || el.placeholder || el.getAttribute('aria-label') || el.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 24);
  return `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${classes}${text ? ` "${text}"` : ''}`;
};
const styleByElement = new Map();
const style = el => { if (!styleByElement.has(el)) styleByElement.set(el, getComputedStyle(el)); return styleByElement.get(el); };
const isShown = el => { const rect = el.getBoundingClientRect(); return rect.width > 0 && rect.height > 0 && (el.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }) ?? true); };
const elements = [...root.querySelectorAll('*')].filter(el => !el.ownerSVGElement && !el.closest('script, style, template, noscript, head') && isShown(el));
const rectOf = el => el.getBoundingClientRect();
const hasColor = color => color && !/rgba?\([^)]*,\s*0\)$|transparent/.test(color) && !/\/\s*0\)$/.test(color);
// A shadow draws a box when it blurs, spreads (a ring) or offsets on both axes; an inset line on one side is a hairline.
const isBoxShadow = shadow => shadow !== 'none' && shadow.split(/,(?![^(]*\))/).some(part => {
  const [x = 0, y = 0, blur = 0, spread = 0] = (part.replace(/rgba?\([^)]*\)/g, '').match(/-?[\d.]+px/g) ?? []).map(parseFloat);
  return blur > 0 || spread > 0 || (x !== 0 && y !== 0);
});
// A surface has a fill, a shadow or a border on every side; a single hairline (border-top) is no box.
const isSurface = el => {
  if (el === document.body || el === document.documentElement || el.matches('td, th')) return false;
  const s = style(el);
  return hasColor(s.backgroundColor) || s.backgroundImage !== 'none' || isBoxShadow(s.boxShadow) || ['Top', 'Right', 'Bottom', 'Left'].every(side => px(s[`border${side}Width`]) > 0 && hasColor(s[`border${side}Color`]));
};
// Transformed elements (a scaled selection, a moving pill) are measured where layout put them, not where they are drawn.
const isTransformed = el => { const s = style(el); return s.transform !== 'none' || (s.scale && s.scale !== 'none') || (s.translate && s.translate !== 'none') || (s.rotate && s.rotate !== 'none'); };
const surfaceOf = (el, includeSelf) => { for (let node = includeSelf ? el : el.parentElement; node && node !== root.parentElement; node = node.parentElement) if (node === root || isSurface(node)) return node; return root; };
const innerBox = el => { const r = rectOf(el), s = style(el); return { top: r.top + px(s.borderTopWidth), left: r.left + px(s.borderLeftWidth), bottom: r.bottom - px(s.borderBottomWidth), right: r.right - px(s.borderRightWidth) }; };

// Font metrics: where the capitals start and the baseline sits inside a line box.
const canvas = document.createElement('canvas').getContext('2d');
const metricsByFont = new Map();
const metrics = s => {
  const font = `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
  if (!metricsByFont.has(font)) {
    canvas.font = font;
    const capital = canvas.measureText('H'), lower = canvas.measureText('x');
    metricsByFont.set(font, { ascent: capital.fontBoundingBoxAscent, descent: capital.fontBoundingBoxDescent, cap: capital.actualBoundingBoxAscent, xHeight: lower.actualBoundingBoxAscent });
  }
  return metricsByFont.get(font);
};
// Text is centered on its cap height whatever its case; symbols (arrows, ⌘, +) don't sit on it and are measured by their box.
const inkTop = (baseline, text, s, m) => baseline - m.cap;
const isSymbolOnly = text => !/[\p{L}\p{N}]/u.test(text);
// A lone symbol (+, ×, ↺) is measured by its glyph's own ink: its font puts it off the line box's center.
const glyphInk = (text, rect, baseline, s) => {
  if (!isSymbolOnly(text) || text.trim().length > 2) return null;
  canvas.font = `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
  const glyph = canvas.measureText(text.trim()), x = rect.left + (rect.width - glyph.width) / 2;
  return { left: x - glyph.actualBoundingBoxLeft, right: x + glyph.actualBoundingBoxRight, top: baseline - glyph.actualBoundingBoxAscent, bottom: baseline + glyph.actualBoundingBoxDescent };
};
const inks = [];
for (const el of elements) {
  const s = style(el), m = metrics(s);
  if (el.matches('input:not([type=checkbox]):not([type=radio]):not([type=range]), textarea')) {
    const text = el.value || el.placeholder;
    if (!text || el.tagName === 'TEXTAREA') continue;
    const box = innerBox(el), contentTop = box.top + px(s.paddingTop), contentHeight = box.bottom - px(s.paddingBottom) - contentTop;
    const baseline = contentTop + (contentHeight - (m.ascent + m.descent)) / 2 + m.ascent;
    canvas.font = `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
    const left = box.left + px(s.paddingLeft);
    inks.push({ el, left, right: left + canvas.measureText(text).width, top: inkTop(baseline, text, s, m), bottom: baseline, baseline, isLineStart: true, isSymbol: isSymbolOnly(text) });
    continue;
  }
  let isFirst = true;
  for (const node of el.childNodes) {
    if (node.nodeType !== Node.TEXT_NODE || !node.textContent.trim()) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const rect of range.getClientRects()) {
      if (rect.width < 1) continue;
      const baseline = rect.top + (rect.height - (m.ascent + m.descent)) / 2 + m.ascent;
      inks.push({ el, left: rect.left, right: rect.right, top: inkTop(baseline, node.textContent, s, m), bottom: baseline, baseline, isLineStart: isFirst && s.display !== 'inline' && s.textAlign !== 'center' && s.textAlign !== 'right' && !el.closest('[style*="transform"], [style*="scale"]') && !isTransformed(el), isSymbol: isSymbolOnly(node.textContent), glyph: glyphInk(node.textContent, rect, baseline, s) });
      isFirst = false;
    }
  }
}
const surfaces = elements.filter(isSurface);
const objects = elements.filter(el => el.matches('svg, img, canvas, video, input[type=checkbox], input[type=radio]') || isSurface(el));

// grid: padding, margin, gap and control heights off the 4 px scale.
const offGrid = {};
const isOffGrid = v => Math.abs(v) > 2 && Math.abs(Math.round(v * 100) / 100) % 4 !== 0;
for (const el of elements) {
  const s = style(el), values = [];
  for (const side of ['Top', 'Right', 'Bottom', 'Left']) values.push(['padding', px(s[`padding${side}`])]);
  // Margins over 32 px are almost always auto margins resolved to pixels.
  for (const margin of [s.marginTop, s.marginBottom, s.marginLeft, s.marginRight]) if (Math.abs(px(margin)) <= 32) values.push(['margin', px(margin)]);
  if (/flex|grid/.test(s.display)) values.push(['gap', px(s.rowGap)], ['gap', px(s.columnGap)]);
  if (el.matches('button, input, select') && !isTransformed(el)) values.push(['height', rectOf(el).height]);
  for (const [property, v] of values) if (isOffGrid(v) && !ignores(el, 'grid')) (offGrid[`${property} ${round(v)}px`] ??= []).push(label(el));
}
for (const [key, labels] of Object.entries(offGrid)) report('grid', null, `${key} on ${labels.slice(0, 3).join(', ')}${labels.length > 3 ? ` (+${labels.length - 3})` : ''}: use the 4px scale`);

// edge: left edges 1-3 px apart inside one surface, text against text and boxes (40×20 px or larger) against boxes.
const edgesByGroup = new Map();
const addEdge = (key, x, what, el) => { if (!edgesByGroup.has(key)) edgesByGroup.set(key, []); edgesByGroup.get(key).push({ x, what, el }); };
const surfaceKeys = new Map(), keyOf = (surface, kind) => { if (!surfaceKeys.has(surface)) surfaceKeys.set(surface, surfaceKeys.size); return `${surfaceKeys.get(surface)}:${kind}`; };
// A text or a box counts only when it leads its line: no earlier sibling sits to its left on the same line.
// For text, only a sibling with text counts: an icon before it is fine.
const leadsItsLine = (el, isText) => { const r = rectOf(el); for (let sibling = el.previousElementSibling; sibling; sibling = sibling.previousElementSibling) { const s = rectOf(sibling); if (isText && !sibling.innerText?.trim() && !sibling.value) continue; if (s.width && s.right <= r.left + 1 && s.bottom > r.top && s.top < r.bottom) return false; } return true; };
for (const ink of inks) if (ink.isLineStart && !ignores(ink.el, 'edge') && leadsItsLine(ink.el, true)) addEdge(keyOf(surfaceOf(ink.el, true), 'text'), ink.left, `text ${label(ink.el)}`, ink.el);
for (const el of surfaces) { const r = rectOf(el); if (r.width >= 40 && r.height >= 20 && !isTransformed(el) && leadsItsLine(el)) addEdge(keyOf(surfaceOf(el, false), 'box'), r.left, `box ${label(el)}`, el); }
const edgesBySurface = edgesByGroup;
for (const edges of edgesBySurface.values()) {
  edges.sort((a, b) => a.x - b.x);
  for (let i = 1; i < edges.length; i++) {
    const distance = edges[i].x - edges[i - 1].x;
    if (distance >= 0.75 && distance <= 3) report('edge', edges[i].el, `${edges[i - 1].what} starts at x ${round(edges[i - 1].x)}, ${edges[i].what} at x ${round(edges[i].x)}: align them or separate them by 8px or more`);
  }
}

// inset: a surface whose content sits 1-4 px off-center, measured to the ink (cap height to baseline).
const contentBySurface = new Map();
const addContent = (surface, box) => { if (!contentBySurface.has(surface)) contentBySurface.set(surface, []); contentBySurface.get(surface).push(box); };
for (const ink of inks) addContent(surfaceOf(ink.el, true), ink.glyph ? { ...ink, ...ink.glyph, isObject: true } : ink.isSymbol ? { ...ink, top: rectOf(ink.el).top, bottom: rectOf(ink.el).bottom } : ink);
// An object the data places (a bar's span, a marker at a value) through its inline style is no padding.
const isPlacedByData = el => /(^|;)\s*(left|right|top|bottom|width|height)\s*:/.test(el.getAttribute('style') ?? '');
for (const el of objects) if (!isPlacedByData(el)) addContent(surfaceOf(el, false), { ...rectOf(el).toJSON(), el, isObject: true });
for (const surface of surfaces) {
  const contents = contentBySurface.get(surface);
  if (!contents || surface.scrollHeight > surface.clientHeight + 1 || rectOf(surface).height > 600) continue;
  const box = innerBox(surface);
  const top = Math.min(...contents.map(c => c.top)) - box.top, bottom = box.bottom - Math.max(...contents.map(c => c.bottom));
  const left = Math.min(...contents.map(c => c.left)) - box.left, right = box.right - Math.max(...contents.map(c => c.right));
  if (top < 0 || bottom < 0) continue;
  const isNearMiss = difference => round(Math.abs(difference)) >= 1 && Math.abs(difference) <= 4;
  const isOneLine = contents.filter(c => !c.isObject).every((c, _, all) => Math.abs(c.baseline - all[0].baseline) < 1);
  if (isNearMiss(top - bottom)) report('inset', surface, `${label(surface)} has ${round(top)}px above its content and ${round(bottom)}px below (ink to edge)`);
  if (isOneLine && left >= 0 && right >= 0 && isNearMiss(left - right)) report('inset', surface, `${label(surface)} has ${round(left)}px left of its content and ${round(right)}px right`);
  // icon-center: an icon beside a single line of text, centered on the cap height.
  const lineInks = contents.filter(c => !c.isObject && !c.isSymbol);
  if (lineInks.length && lineInks.every(ink => Math.abs(ink.baseline - lineInks[0].baseline) < 1)) {
    const textCenter = (Math.min(...lineInks.map(i => i.top)) + lineInks[0].baseline) / 2;
    for (const icon of contents.filter(c => c.isObject && c.el.matches('svg, img'))) {
      const offset = (icon.top + icon.bottom) / 2 - textCenter;
      if (Math.abs(offset) > 1 && Math.abs(offset) <= 4 && icon.bottom > lineInks[0].top && icon.top < lineInks[0].baseline) report('icon-center', icon.el, `${label(icon.el)} sits ${round(Math.abs(offset))}px ${offset > 0 ? 'below' : 'above'} the center of the text beside it in ${label(surface)}`);
    }
  }
}

// baseline: texts side by side in a flex or grid row (a label and its count) whose baselines differ.
// Flex and grid center boxes, not baselines, so two font sizes in one row sit at different heights.
for (const el of elements) {
  if (!/flex|grid/.test(style(el).display)) continue;
  const rowInks = inks.filter(ink => !ink.isSymbol && (ink.el === el || ink.el.parentElement === el));
  for (let i = 1; i < rowInks.length; i++) {
    const a = rowInks[0], b = rowInks[i];
    const isSameLine = b.top < a.bottom && a.top < b.bottom, difference = Math.abs(a.baseline - b.baseline);
    if (isSameLine && difference >= 0.5 && difference <= 3) { report('baseline', el, `in ${label(el)} "${a.el.innerText?.trim().slice(0, 16) || ''}" and ${label(b.el)} sit on baselines ${round(difference)}px apart: align them on the baseline`); break; }
  }
}

// same-class: elements with the same tag and classes, inside the same component (nearest ancestor with an id),
// with different spacing, radius or type. Only properties that render are compared.
const groups = {};
for (const el of elements) if (el.classList.length) (groups[`${el.tagName.toLowerCase()}.${[...el.classList].sort().join('.')} in #${el.parentElement?.closest('[id]')?.id ?? 'page'}`] ??= []).push(el);
const boxProperties = ['paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft'], textProperties = ['fontSize', 'fontWeight', 'lineHeight'], flowProperties = ['rowGap', 'columnGap'];
const isEdgeChild = el => !el.previousElementSibling || !el.nextElementSibling;
for (const [key, members] of Object.entries(groups)) {
  if (members.length < 2) continue;
  const hasText = members.every(el => el.innerText?.trim()), hasChildren = members.every(el => el.children.length > 1);
  const isSameSize = new Set(members.map(el => round(rectOf(el).width))).size === 1;
  const compared = [...boxProperties, ...(hasText ? textProperties : []), ...(hasChildren && /flex|grid/.test(style(members[0]).display) ? flowProperties : []), ...(isSameSize ? ['borderTopLeftRadius'] : [])];
  for (const property of compared) {
    const comparable = /Top|Bottom/.test(property) && property.startsWith('padding') ? members.filter(el => !isEdgeChild(el)) : members;
    const values = [...new Set(comparable.map(el => style(el)[property]))];
    if (values.length > 1) report('same-class', members[0], `${key} has ${property} ${values.slice(0, 4).join(' / ')} across ${members.length} copies`);
  }
  if (members[0].matches('button, input, select, [role=button], [role=option]')) {
    const heights = [...new Set(members.map(el => round(rectOf(el).height)))];
    if (heights.length > 1) report('same-class', members[0], `${key} has heights ${heights.join(' / ')}px`);
  }
}

// gap: the same pair of neighbours separated by different distances.
const gapsByPair = {};
for (const el of elements) {
  let next = el.nextElementSibling;
  while (next && !elements.includes(next)) next = next.nextElementSibling;
  if (!next || !el.classList.length || !next.classList.length || isTransformed(el) || isTransformed(next) || ['absolute', 'fixed'].includes(style(el).position) || ['absolute', 'fixed'].includes(style(next).position)) continue;
  const a = rectOf(el), b = rectOf(next);
  const direction = b.top >= a.bottom - 0.5 ? 'below' : b.left >= a.right - 0.5 ? 'beside' : null;
  if (!direction) continue;
  const key = `.${el.classList[0]} → .${next.classList[0]} (${direction})`;
  (gapsByPair[key] ??= []).push({ gap: round(direction === 'below' ? b.top - a.bottom : b.left - a.right), el });
}
for (const [key, gaps] of Object.entries(gapsByPair)) {
  const values = [...new Set(gaps.map(g => g.gap))];
  if (values.length > 1 && Math.max(...values) - Math.min(...values) >= 0.75) report('gap', gaps[0].el, `${key} is ${values.slice(0, 5).join(' / ')}px apart in different places`);
}

// radius: nested corners that are not concentric (inner = outer - inset).
for (const el of surfaces) {
  const parent = surfaceOf(el, false);
  if (parent === root && !isSurface(root)) continue;
  const inner = px(style(el).borderTopLeftRadius), outer = px(style(parent).borderTopLeftRadius);
  const box = innerBox(parent), r = rectOf(el), parentRect = rectOf(parent);
  const isPill = (radius, rect) => radius >= Math.min(rect.width, rect.height) / 2 - 1;
  if (!outer || isPill(inner, r) || isPill(outer, parentRect)) continue;
  const corners = [[r.left - box.left, r.top - box.top], [box.right - r.right, r.top - box.top], [r.left - box.left, box.bottom - r.bottom], [box.right - r.right, box.bottom - r.bottom]].filter(([h, v]) => h >= 0 && v >= 0 && h <= 12 && v <= 12);
  if (!corners.length) continue;
  const inset = Math.min(...corners.map(([h, v]) => (h + v) / 2)), expected = Math.max(0, outer - inset);
  const isClipped = /hidden|clip/.test(style(parent).overflow) && inner < expected;
  if (!isClipped && (inner > expected + 2 || (expected >= 6 && inner < expected - 4))) report('radius', el, `${label(el)} has radius ${round(inner)}px inside ${label(parent)} (${round(outer)}px) at ${round(inset)}px inset: use about ${round(expected)}px`);
}

// type: too many sizes, or text too small to read.
// Text under data-ui-ignore="type" (a shared component with its own scale) stays out of the count.
const sizes = [...new Set(inks.filter(ink => !ignores(ink.el, 'type')).map(ink => style(ink.el).fontSize))].sort((a, b) => px(a) - px(b));
if (sizes.length > 5) report('type', null, `${sizes.length} font sizes (${sizes.join(', ')}): keep 5 or fewer`);
for (const ink of inks) if (px(style(ink.el).fontSize) < 12) report('type', ink.el, `${label(ink.el)} is ${style(ink.el).fontSize}`);

// hit: interactive targets under 40 px with a pointer (44 px on touch). A pseudo-element that covers the target counts
// as its hit area, and a label around a checkbox as its target. A hit area may shrink, never below 24 px, only where
// the next target is too close for it to reach full size; an inline link inside a sentence is exempt.
const minHit = matchMedia('(pointer: coarse)').matches ? 44 : 40;
const controls = elements.filter(el => el.matches('button, a[href], input, select, textarea, summary, [role=button], [role=option], [role=tab], [role=switch], [role=checkbox], [tabindex]:not([tabindex="-1"])'));
const targetOf = el => el.closest('label') ?? el;
const blockOf = el => { let node = el.parentElement; while (node?.parentElement && style(node).display === 'inline') node = node.parentElement; return node; };
const isInSentence = el => el.matches('a') && style(el).display === 'inline' && (blockOf(el)?.innerText ?? '').trim().length > el.innerText.trim().length + 1;
const gapBetween = (a, b) => Math.max(0, b.left - a.right, a.left - b.right, b.top - a.bottom, a.top - b.bottom);
for (const el of controls) {
  if (isInSentence(el) || el.matches('textarea, input:not([type=checkbox], [type=radio], [type=range])')) continue;
  const target = targetOf(el), r = rectOf(target);
  if (target !== el && controls.includes(target)) continue;
  const pseudoSizes = ['::before', '::after'].map(pseudo => { const s = getComputedStyle(target, pseudo); return s.content !== 'none' && /absolute|fixed/.test(s.position) ? [px(s.width), px(s.height)] : [0, 0]; }).filter(([w, h]) => w >= r.width - 0.5 && h >= r.height - 0.5);
  const width = Math.max(r.width, ...pseudoSizes.map(([w]) => w)), height = Math.max(r.height, ...pseudoSizes.map(([, h]) => h));
  if (width >= minHit - 0.5 && height >= minHit - 0.5) continue;
  const nearestGap = Math.min(Infinity, ...controls.filter(other => other !== el && other !== target && !other.contains(el) && !el.contains(other)).map(other => gapBetween(r, rectOf(targetOf(other)))));
  const isCrowded = pseudoSizes.length && Math.min(width, height) >= 24 && Math.min(r.width, r.height) + nearestGap < minHit;
  if (!isCrowded) report('hit', el, `${label(el)} has a ${round(width)}×${round(height)}px target: give it a ${minHit}px hit area with a centered pseudo-element`);
}

// contrast: text under 4.5:1 (3:1 from 24 px, or 18.7 px bold) against the background behind it.
const canvasContext = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
const rgbaOf = color => { canvasContext.clearRect(0, 0, 1, 1); canvasContext.fillStyle = '#000'; canvasContext.fillStyle = color; canvasContext.fillRect(0, 0, 1, 1); const [r, g, b, a] = canvasContext.getImageData(0, 0, 1, 1).data; return [r, g, b, a / 255]; };
const blend = (top, bottom) => top.slice(0, 3).map((channel, i) => channel * top[3] + bottom[i] * (1 - top[3])).concat(1);
// The page canvas: white, or dark under color-scheme: dark when no element paints a background.
const canvasColor = (() => { const probe = document.createElement('div'); probe.style.background = 'Canvas'; document.documentElement.append(probe); const color = rgbaOf(getComputedStyle(probe).backgroundColor); probe.remove(); return color; })();
const paints = s => s.backgroundImage !== 'none' || rgbaOf(s.backgroundColor)[3] > 0;
// Layers whose paint can't be read from the element's ancestors: positioned elements with an image or a fill, and media.
const positionedLayers = elements.filter(el => el.matches('img, video, canvas, svg, picture, iframe') || (/absolute|fixed/.test(style(el).position) && paints(style(el))));
const overlaps = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0;
// A positioned pseudo-element's box: its offsets from the padding box of its containing block (the viewport when fixed).
const pseudoRect = (node, s) => {
  let block = node;
  while (s.position === 'absolute' && block.parentElement && style(block).position === 'static') block = block.parentElement;
  const b = s.position === 'fixed' ? { left: 0, top: 0 } : rectOf(block), bs = s.position === 'fixed' ? null : style(block);
  const left = b.left + (bs ? px(bs.borderLeftWidth) : 0) + px(s.left), top = b.top + (bs ? px(bs.borderTopWidth) : 0) + px(s.top);
  return { left, top, right: left + px(s.width), bottom: top + px(s.height) };
};
// A painted pseudo-element of the element or an ancestor that lies behind its text (a gradient overlay on a card).
const hasPaintedPseudoUnder = (node, textRect) => ['::before', '::after'].some(pseudo => { const s = getComputedStyle(node, pseudo); return s.content !== 'none' && /absolute|fixed/.test(s.position) && paints(s) && overlaps(pseudoRect(node, s), textRect); });
// The background behind an element: its own and its ancestors' fills blended down to the canvas, with each fill and the
// text faded by the opacity of their element and its ancestors; null under an image, a gradient or a positioned layer.
const backgroundBehind = el => {
  const chain = [];
  for (let node = el; node; node = node.parentElement) chain.push(node);
  const opacities = [];
  for (let i = chain.length - 1, product = 1; i >= 0; i--) { product *= parseFloat(style(chain[i]).opacity); opacities[i] = product; }
  const r = rectOf(el);
  if (positionedLayers.some(layer => !layer.contains(el) && !el.contains(layer) && overlaps(r, rectOf(layer)))) return null;
  const layers = [];
  for (let i = 0; i < chain.length; i++) {
    const s = style(chain[i]);
    if (s.backgroundImage !== 'none' || hasPaintedPseudoUnder(chain[i], r)) return null;
    const fill = rgbaOf(s.backgroundColor);
    fill[3] *= opacities[i];
    if (fill[3] > 0) { layers.push(fill); if (fill[3] >= 1) break; }
  }
  return { color: layers.reduceRight((below, layer) => blend(layer, below), canvasColor), opacity: opacities[0] };
};
const luminance = ([r, g, b]) => { const [R, G, B] = [r, g, b].map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * R + 0.7152 * G + 0.0722 * B; };
const contrastOf = (a, b) => { const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
for (const el of new Set(inks.map(ink => ink.el))) {
  const s = style(el);
  if (el.closest(':disabled, [aria-disabled=true], [inert]')) continue;
  const background = backgroundBehind(el);
  if (!background) continue;
  const isLarge = px(s.fontSize) >= 24 || (px(s.fontSize) >= 18.66 && parseInt(s.fontWeight) >= 700);
  // An empty field shows its placeholder, in the ::placeholder color.
  const color = rgbaOf(el.matches('input, textarea') && !el.value ? getComputedStyle(el, '::placeholder').color : s.color);
  color[3] *= background.opacity;
  const ratio = contrastOf(blend(color, background.color), background.color), minimum = isLarge ? 3 : 4.5;
  if (ratio < minimum) report('contrast', el, `${label(el)} has contrast ${round(ratio)}:1: make it ${minimum}:1 or more`);
}

// focus: a rule that removes the focus outline of a control in the audited root without drawing another ring.
// :focus { outline: none } is fine when a :focus-visible rule gives the same control its ring back.
const focusRules = [];
const collectFocus = rules => { for (const rule of rules) { if (rule.cssRules) collectFocus(rule.cssRules); if (rule.style && /:focus/.test(rule.selectorText ?? '')) focusRules.push(rule); } };
for (const sheet of document.styleSheets) { try { collectFocus(sheet.cssRules); } catch { /* a cross-origin sheet (web fonts) can't be read */ } }
const selectorParts = selector => selector.split(/,(?![^(]*\))/).map(part => part.trim());
const withoutFocus = part => part.replace(/:not\(:focus(-visible)?\)/g, '').replace(/:focus(-visible|-within)?/g, '') || '*';
const matching = part => { try { return [...root.querySelectorAll(withoutFocus(part))].filter(el => elements.includes(el) || el === root); } catch { return []; } };
const removesOutline = st => st.outlineStyle === 'none' || /^0(px)?$/.test(st.outlineWidth) || /^(none|0(px)?)$/.test(st.getPropertyValue('outline').trim());
const drawsRing = st => /\d|var\(/.test(st.boxShadow) || Boolean(st.borderColor) || (!removesOutline(st) && /solid|dashed|dotted|double|auto|var\(/.test(st.outlineStyle || st.getPropertyValue('outline')));
const ringRestorers = focusRules.filter(rule => drawsRing(rule.style)).flatMap(rule => selectorParts(rule.selectorText).filter(part => /:focus-visible/.test(part) && !/:not\(:focus-visible\)/.test(part)));
for (const rule of focusRules) {
  if (!removesOutline(rule.style) || drawsRing(rule.style)) continue;
  for (const part of selectorParts(rule.selectorText).filter(part => /:focus/.test(part) && !/:not\(:focus-visible\)/.test(part))) {
    const isVisibleFocus = /:focus-visible/.test(part);
    const bare = matching(part).find(el => isVisibleFocus || !ringRestorers.some(restorer => { try { return el.matches(withoutFocus(restorer)); } catch { return false; } }));
    if (bare) { report('focus', bare, `${part} removes the focus outline of ${label(bare)}: keep a visible ring in a neutral color`); break; }
  }
}

// text: headings that can wrap without text-wrap balance, body text over 75 characters a line, and tracking off its size.
for (const el of new Set(inks.map(ink => ink.el))) {
  const s = style(el), size = px(s.fontSize), tracking = s.letterSpacing === 'normal' ? 0 : px(s.letterSpacing) / size, text = (el.innerText ?? el.textContent).trim();
  const wrap = s.textWrapStyle ?? s.textWrap ?? '', canWrap = s.textWrapMode !== 'nowrap' && !/^(nowrap|pre)$/.test(s.whiteSpace);
  if (el.matches('h1, h2, h3, h4') && canWrap && !/balance/.test(wrap)) report('text', el, `${label(el)} wraps without text-wrap: balance`);
  const lineHeight = px(s.lineHeight) || size * 1.2, contentHeight = rectOf(el).height - px(s.paddingTop) - px(s.paddingBottom) - px(s.borderTopWidth) - px(s.borderBottomWidth), lines = Math.round(contentHeight / lineHeight);
  if (el.matches('p, li, dd, blockquote') && lines >= 3 && text.length / lines > 75) report('text', el, `${label(el)} runs about ${Math.round(text.length / lines)} characters a line: keep 45-75`);
  if (s.textTransform === 'uppercase' && text.length > 1 && tracking < 0.07) report('text', el, `${label(el)} is uppercase with ${round(tracking * 100) / 100}em tracking: use 0.08em`);
  else if (size >= 48 && Math.abs(tracking + 0.022) > 0.006) report('text', el, `${label(el)} is ${round(size)}px with ${round(tracking * 1000) / 1000}em tracking: use -0.022em`);
  else if (size >= 28 && size < 48 && Math.abs(tracking + 0.01) > 0.006) report('text', el, `${label(el)} is ${round(size)}px with ${round(tracking * 1000) / 1000}em tracking: use -0.01em`);
}

// clip: content cut by overflow hidden without an ellipsis.
for (const el of elements) {
  const s = style(el);
  // A visually hidden label (1 px box) is cut on purpose.
  if (!el.innerText?.trim() || s.textOverflow === 'ellipsis' || rectOf(el).width <= 1 || rectOf(el).height <= 1) continue;
  const cutX = /hidden|clip/.test(s.overflowX) ? el.scrollWidth - el.clientWidth : 0, cutY = /hidden|clip/.test(s.overflowY) ? el.scrollHeight - el.clientHeight : 0;
  if (cutX > 1 || cutY > 1) report('clip', el, `${label(el)} cuts ${round(Math.max(cutX, cutY))}px of its content`);
}

// overlap: in-flow siblings that overlap.
for (const el of elements) {
  const s = style(el);
  if (['absolute', 'fixed'].includes(s.position) || s.float !== 'none' || s.display === 'inline') continue;
  let next = el.nextElementSibling;
  while (next && (!elements.includes(next) || ['absolute', 'fixed'].includes(style(next).position))) next = next.nextElementSibling;
  if (!next) continue;
  const a = rectOf(el), b = rectOf(next);
  const width = Math.min(a.right, b.right) - Math.max(a.left, b.left), height = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  if (width > 1 && height > 1) report('overlap', el, `${label(el)} overlaps ${label(next)} by ${round(Math.min(width, height))}px`);
}

// ring: an inset shadow drawn as an outline. The browser snaps borders to device pixels but not shadows, so a shadow
// ring on a box at a fractional position, or of a fractional width, comes out thicker on one side (checked at 1x and 2x).
for (const el of elements) {
  const shadow = style(el).boxShadow;
  if (!shadow.includes('inset')) continue;
  for (const part of shadow.split(/,(?![^(]*\))/).filter(part => part.includes('inset'))) {
    const [, , blur = 0, spread = 0] = (part.replace(/(rgba?|color|oklch|hsla?)\([^)]*\)/g, '').match(/-?[\d.]+px/g) ?? []).map(parseFloat);
    if (blur > 0 || spread <= 0) continue;
    const r = rectOf(el), isOff = [1, 2].some(scale => [r.left, r.top, r.right, r.bottom, spread].some(v => Math.abs(v * scale - Math.round(v * scale)) > 0.01));
    if (isOff) { report('ring', el, `${label(el)} draws a ${round(spread)}px ring with an inset shadow at ${round(r.left)},${round(r.top)}: the ring comes out uneven; use a border`); break; }
  }
}
// separator: facts chained in one line with a dot, bullet or bar ("Paris · 3 nights").
for (const el of elements) {
  const ownText = [...el.childNodes].filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.textContent).join('');
  if (el.closest('code, pre, kbd, .katex')) continue;
  const separators = ownText.match(/\S\s+[·•|]\s+\S/g);
  if (separators || (/^\s*[·•|]\s*$/.test(el.textContent) && el.previousElementSibling && el.nextElementSibling)) report('separator', el, `${label(el)} chains facts with "${(separators?.[0] ?? el.textContent).replace(/[^·•|]/g, '')}": give each fact its own place`);
}

return Object.values(findingsByRule).flatMap(lines => lines.length > 10 ? [...lines.slice(0, 10), `${lines[0].split(':')[0]}: +${lines.length - 10} more`] : lines);
};
uiLayout(globalThis.uiRoot ?? 'body');
