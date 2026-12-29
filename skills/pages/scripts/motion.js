// Motion checks on CSS transitions and animations. Run this file once per page load, then:
//   uiMotion.lint()                         findings from the style sheets
//   await uiMotion.record(trigger)          the motions a trigger starts, sampled every 16 ms, with findings: for each
//                                           handled key, typing, hover and state change
//   await uiMotion.pair(open, close)        both records, plus whether the exit is shorter than the entrance
//   await uiMotion.freeze(trigger, ms)      holds every motion the trigger starts at ms, for a screenshot: at 0, 25, 50 and
//                                           100 % of each entrance and exit, for clipped content, a flash of a wrong
//                                           state and two leading movements
//   uiMotion.release()                      lets the frozen motions finish
//   uiMotion.watch({ root, frameWidth })    starts the hover test on a component, after a screenshot at each scroll
//                                           position; returns the path [x, y, element, rest s] to hover in order with the
//                                           computer tool, in the screenshot frame of width frameWidth
//   uiMotion.stop()                         flicker, jitter, shifts, looks (one element with two hover states) and strays
//                                           (a hover state from a pointer outside the element) along the path
//   uiMotion.watchDrag(el)                  starts the drag test on a draggable element; drag it with the computer tool's
//                                           left_click_drag (about two pointer moves: the fastest drag there is), in each
//                                           direction and past the bounds
//   uiMotion.stopDrag()                     how far the element fell behind the point where it was grabbed
// A trigger is a function that changes the state (dispatches a key, clicks, sets a class). Motion driven by
// requestAnimationFrame in your own code is invisible here: only CSS transitions, CSS animations and WAAPI.
globalThis.uiMotion = (() => {
const layoutProperty = /^(width|height|min-|max-|top|left|right|bottom|inset|margin|padding|gap|row-gap|column-gap|grid-template|flex-basis|font-size|line-height|border-width|letter-spacing)/;
// An expander animates grid-template-rows on purpose; it still moves what follows it.
const isForbiddenLayout = property => layoutProperty.test(property) && property !== 'grid-template-rows';
const movesOrScales = property => /^(all|transform|translate|scale|rotate)$/.test(property);
// var() in a transition resolves against the root's custom properties, then its fallback; one scoped to a component stays as written.
const resolveVariables = text => text.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*((?:[^()]|\([^()]*\))*))?\)/g, (written, name, fallback) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback?.trim() || written);
const easingKeywords = /^(ease|ease-in|ease-out|ease-in-out|linear|step-start|step-end)$/;
// A transition part without a property name (it starts with a time or a curve) transitions every property.
const isEveryProperty = part => { const first = part.trim().split(/\s+/)[0] ?? ''; return first === 'all' || /^[\d.]/.test(first) || easingKeywords.test(first) || /^(cubic-bezier|steps|linear)\(/.test(first); };
const round = n => Math.round(n);
const label = el => {
  if (!el) return '?';
  const classes = [...el.classList].slice(0, 2).map(c => '.' + c).join('');
  const text = (el.getAttribute?.('aria-label') || el.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 20);
  return `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${classes}${text ? ` "${text}"` : ''}`;
};
const nextFrame = () => new Promise(resolve => { const timer = setTimeout(resolve, 100); requestAnimationFrame(() => { clearTimeout(timer); resolve(); }); });
const timingOf = animation => { const t = animation.effect.getComputedTiming(); return { delay: t.delay, duration: t.duration, end: t.endTime, iterations: t.iterations, easing: String(animation.effect.getTiming().easing).slice(0, 48) }; };
const propertyOf = animation => animation.transitionProperty ?? (animation.animationName ? `@keyframes ${animation.animationName}` : [...new Set(animation.effect.getKeyframes().flatMap(k => Object.keys(k)).filter(k => !['offset', 'easing', 'composite', 'computedOffset'].includes(k)))].join(','));
const describe = animation => { const t = timingOf(animation); return `${label(animation.effect.target)}${animation.effect.pseudoElement ?? ''} ${propertyOf(animation)} ${round(t.duration)}ms${t.delay ? ` +${round(t.delay)}ms` : ''} ${t.easing}`; };

// Looping animations: the selectors of rules that loop forever, plus the running animations that do.
const loopingSelectors = () => {
  const selectors = [];
  const visit = rules => { for (const rule of rules) {
    if (rule.media && /prefers-reduced-motion/.test(rule.media.mediaText)) continue;
    if (rule.cssRules) visit(rule.cssRules);
    if (rule.style && (rule.style.animationIterationCount === 'infinite' || /\binfinite\b/.test(rule.style.getPropertyValue('animation')))) selectors.push(rule.selectorText);
  } };
  for (const sheet of document.styleSheets) { try { visit(sheet.cssRules); } catch {} }
  return selectors;
};
let hasLoop = false, stopsLoop = () => false;

function lint() {
  const findings = [];
  const loops = loopingSelectors(), loopingElements = document.getAnimations().filter(animation => animation.effect?.getComputedTiming().iterations === Infinity).map(animation => animation.effect.target);
  hasLoop = loops.length > 0 || loopingElements.length > 0;
  stopsLoop = selector => /spin|load|progress|busy/i.test(selector) || (() => { try { return [...document.querySelectorAll(selector)].some(el => loopingElements.includes(el) || loops.some(loop => { try { return el.matches(loop); } catch { return false; } })); } catch { return false; } })();
  let hasMotion = false, hasReducedMotion = false;
  const visit = rules => {
    for (const rule of rules) {
      if (rule.media && /prefers-reduced-motion(?!\s*:\s*no-preference)/.test(rule.media.mediaText)) {
        hasReducedMotion = true;
        // A rule that stops every animation, or a looping one, also freezes spinners and progress bars.
        for (const inner of rule.cssRules) {
          const duration = inner.style?.animationDuration ?? '', seconds = duration.endsWith('ms') ? parseFloat(duration) / 1000 : parseFloat(duration);
          const stopsAnimations = inner.style && (inner.style.animationName === 'none' || /^none\b/.test(inner.style.getPropertyValue('animation').trim()) || seconds < 0.05);
          // A selector with :not() carves out its exceptions (Chrome writes *:not(.spinner) as :not(.spinner)).
          if (!stopsAnimations || /:not\(/.test(inner.selectorText ?? '')) continue;
          const isBlanket = /(^|[\s,>])\*/.test(inner.selectorText ?? '');
          if ((isBlanket && hasLoop) || (!isBlanket && stopsLoop(inner.selectorText))) findings.push(`reduced-spinner: ${inner.selectorText} stops ${isBlanket ? 'every animation' : 'a looping animation'} under reduced motion: keep spinners and progress bars moving`);
        }
      }
      if (rule instanceof CSSKeyframesRule) {
        for (const keyframe of rule.cssRules) for (const property of keyframe.style) if (isForbiddenLayout(property)) findings.push(`layout: @keyframes ${rule.name} animates ${property}: animate transform or opacity`);
        continue;
      }
      if (rule.style) {
        const selector = rule.selectorText ?? '';
        const transition = resolveVariables(rule.style.getPropertyValue('transition') || '');
        const properties = (rule.style.transitionProperty || '').split(',').map(p => p.trim()).filter(Boolean);
        const durationTexts = rule.style.transitionDuration ? rule.style.transitionDuration.split(',') : transition.split(',').map(part => part.match(/(^|\s)(\d*\.?\d+m?s)\b/)?.[2]);
        const durations = durationTexts.filter(Boolean).map(d => d.trim()).map(d => d.endsWith('ms') ? parseFloat(d) : parseFloat(d) * 1000);
        if (transition || properties.length) {
          hasMotion = true;
          const isAll = properties.includes('all') || (!properties.length && transition.split(/,(?![^(]*\))/).some(isEveryProperty));
          if (isAll) findings.push(`all: ${selector} transitions every property: name each one`);
          for (const property of properties) if (isForbiddenLayout(property)) findings.push(`layout: ${selector} transitions ${property}: animate transform or opacity`);
          for (const property of properties.length ? [] : transition.split(',')) { const name = property.trim().split(/\s+/)[0]; if (isForbiddenLayout(name)) findings.push(`layout: ${selector} transitions ${name}: animate transform or opacity`); }
          // curve: pair each property with its timing function (the list repeats when shorter).
          const curves = (rule.style.transitionTimingFunction || '').split(/,(?![^(]*\))/).map(curve => curve.trim()).filter(Boolean);
          const curvedProperties = properties.length ? properties : transition.split(/,(?![^(]*\))/).map(part => part.trim().split(/\s+/)[0]);
          curvedProperties.forEach((property, i) => {
            const curve = curves.length ? curves[i % curves.length] : (transition.split(/,(?![^(]*\))/)[i] ?? '').replace(/var\([^)]*\)/g, '').match(/\b(ease-in-out|ease-out|ease-in|ease|linear)\b(?![-(])/)?.[1];
            if (!movesOrScales(property) || !curve) return;
            if (/^(ease-out|ease-in-out)$/.test(curve)) findings.push(`curve: ${selector} moves ${property} with the bare ${curve} keyword: use the named cubic-bezier`);
            if (curve === 'linear') findings.push(`curve: ${selector} moves ${property} linearly: linear is only for motion that is time itself`);
          });
          if (durations.some(d => d > 400)) findings.push(`duration: ${selector} transitions for ${Math.max(...durations)}ms: interface motion stays at 400ms or less`);
        }
        const animationName = rule.style.animationName;
        if (animationName && animationName !== 'none') hasMotion = true;
        if (/:hover|:focus|\.(active|selected|sel)\b|\[aria-selected/.test(selector) && rule.style.fontWeight) findings.push(`weight: ${selector} changes font-weight: it reflows the text, change color instead`);
        if (/scale\(\s*0\s*\)|scale:\s*0(\s|;|$)/.test(rule.cssText)) findings.push(`scale-zero: ${selector} scales to 0: enter from 0.95`);
      }
      if (rule.cssRules) visit(rule.cssRules);
    }
  };
  for (const sheet of document.styleSheets) { try { visit(sheet.cssRules); } catch { /* a cross-origin sheet (web fonts) can't be read */ } }
  if (hasMotion && !hasReducedMotion) findings.push('reduced-motion: no @media (prefers-reduced-motion: reduce) rule');
  return findings;
}

async function start(trigger) {
  const running = new Set(document.getAnimations());
  let isKeyboard = false, startedCount = 0;
  const onKey = () => { isKeyboard = true; }, onStart = () => { startedCount++; };
  const keyEvents = ['keydown', 'beforeinput', 'input'];
  for (const name of keyEvents) addEventListener(name, onKey, true);
  addEventListener('transitionrun', onStart, true);
  addEventListener('animationstart', onStart, true);
  const fresh = () => document.getAnimations().filter(a => !running.has(a) && a.playState !== 'finished' && isFinite(timingOf(a).end));
  const animations = new Set();
  const collect = () => { for (const animation of fresh()) { animation.pause(); animations.add(animation); } };
  try { await trigger(); collect(); await nextFrame(); collect(); await nextFrame(); collect(); }
  finally { for (const name of keyEvents) removeEventListener(name, onKey, true); removeEventListener('transitionrun', onStart, true); removeEventListener('animationstart', onStart, true); }
  return { animations: [...animations], isKeyboard, missedCount: Math.max(0, startedCount - animations.size) };
}

const rectsOf = elements => elements.map(el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; });

async function record(trigger, { stepMs = 16, root = document.body } = {}) {
  const watched = [...root.querySelectorAll('*')].filter(el => !el.ownerSVGElement && el.getBoundingClientRect().width > 0).slice(0, 2000);
  const before = rectsOf(watched);
  const { animations, isKeyboard, missedCount } = await start(trigger);
  const findings = [];
  if (missedCount) findings.push(`missed: ${missedCount} motions finished before sampling: show the Browser pane and record again`);
  const targets = [...new Set(animations.map(a => a.effect.target).filter(Boolean))];
  const sampled = [...new Set(targets.flatMap(target => [target, ...[...target.querySelectorAll('*')].filter(el => !el.ownerSVGElement).slice(0, 40)]))].slice(0, 300);
  const end = Math.max(0, ...animations.map(a => timingOf(a).end));
  const frames = [];
  for (let t = 0; t <= end + stepMs; t += stepMs) {
    for (const animation of animations) animation.currentTime = Math.min(t, timingOf(animation).end);
    frames.push(rectsOf(sampled));
  }
  for (const animation of animations) animation.finish();
  const scrollers = [document.scrollingElement, ...root.querySelectorAll('*')].filter(el => el && el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY + (el === document.scrollingElement ? 'auto' : '')));
  const scrollTops = scrollers.map(el => el.scrollTop);
  await nextFrame(); await nextFrame();
  scrollers.forEach((el, i) => { if (Math.abs(el.scrollTop - scrollTops[i]) > 1) findings.push(`scroll: ${label(el)} keeps scrolling after the trigger (smooth scroll)${isKeyboard ? ': keyboard scrolls jump' : ''}`); });
  const settled = rectsOf(sampled);

  for (const animation of animations) {
    const t = timingOf(animation), property = propertyOf(animation), name = `${label(animation.effect.target)} ${property}`;
    if (isKeyboard && t.duration > 0) findings.push(`keyboard: a key press animates ${name} for ${round(t.duration)}ms: keyboard moves show on the next frame`);
    if (t.duration > 400) findings.push(`duration: ${name} runs ${round(t.duration)}ms: interface motion stays at 400ms or less`);
    if (isForbiddenLayout(property)) findings.push(`layout: ${name} animates a layout property: animate transform or opacity`);
  }
  // stagger: copies of one element (same parent, tag and classes) entering at different delays.
  const copiesByKind = {};
  for (const animation of animations) {
    const target = animation.effect.target;
    if (target?.parentElement) (copiesByKind[`${label(target.parentElement)} > ${[target.tagName.toLowerCase(), ...[...target.classList].sort()].join('.')} ${propertyOf(animation)}`] ??= []).push(timingOf(animation).delay);
  }
  for (const [kind, delays] of Object.entries(copiesByKind)) {
    const steps = [...new Set(delays.map(round))].sort((a, b) => a - b);
    if (steps.length < 2) continue;
    const gaps = steps.slice(1).map((delay, i) => delay - steps[i]);
    if (steps.length > 6) findings.push(`stagger: ${kind} staggers ${steps.length} copies: stagger only the first 6, the rest arrive with the sixth`);
    if (gaps.some(gap => gap < 30 || gap > 50)) findings.push(`stagger: ${kind} copies start ${gaps.join(', ')}ms apart: space copies 30-50ms`);
  }
  sampled.forEach((el, i) => {
    const series = frames.map(frame => frame[i]);
    const deltas = series.map((rect, f) => f ? Math.max(...rect.map((v, k) => Math.abs(v - series[f - 1][k]))) : 0);
    for (let f = 1; f < deltas.length; f++) {
      const neighbour = Math.max(deltas[f - 1] ?? 0, deltas[f + 1] ?? 0);
      if (deltas[f] > 8 && deltas[f] > 3 * neighbour) { findings.push(`pop: ${label(el)} jumps ${round(deltas[f])}px at ${f * stepMs}ms`); break; }
    }
    const last = series.at(-1), snap = Math.max(...last.map((v, k) => Math.abs(v - settled[i][k])));
    if (snap > 1) findings.push(`snap: ${label(el)} moves ${round(snap)}px after its motion ends`);
    if (targets.includes(el)) for (const k of [0, 1, 2, 3]) {
      const from = series[0][k], to = settled[i][k], travel = to - from;
      if (Math.abs(travel) < 2) continue;
      const overshoot = Math.max(...series.map(rect => (rect[k] - to) * Math.sign(travel)));
      if (overshoot > Math.max(1.5, Math.abs(travel) * 0.02)) { findings.push(`bounce: ${label(el)} passes its end by ${round(overshoot)}px: interface motion settles without bounce`); break; }
    }
  });
  // shift: elements that moved without moving themselves. A layout animation moves what follows it, already reported.
  const after = rectsOf(watched);
  const hasLayoutAnimation = animations.some(animation => layoutProperty.test(propertyOf(animation)));
  const isOnScreen = rect => rect[1] + rect[3] > 0 && rect[1] < innerHeight && rect[0] + rect[2] > 0 && rect[0] < innerWidth;
  const moved = hasLayoutAnimation || isKeyboard ? [] : watched.filter((el, i) => el.isConnected && isOnScreen(after[i]) && !sampled.includes(el) && !targets.some(target => target.contains(el)) && after[i][2] > 0 && Math.max(Math.abs(after[i][0] - before[i][0]), Math.abs(after[i][1] - before[i][1])) > 2);
  const outermost = moved.filter(el => !moved.some(other => other !== el && other.contains(el)));
  for (const el of outermost.slice(0, 8)) { const i = watched.indexOf(el); findings.push(`shift: ${label(el)} moved ${round(after[i][0] - before[i][0])}, ${round(after[i][1] - before[i][1])}px with no motion (fine when content before it changed)`); }
  const clocks = [...new Set(animations.map(a => { const t = timingOf(a); return `${round(t.duration)}ms ${t.easing}`; }))];
  if (clocks.length > 2) findings.push(`clocks: ${clocks.length} durations or curves run at once (${clocks.join(' | ')}): one motion leads, paired parts share a clock`);
  return { end: round(end), motions: animations.map(describe), findings };
}

async function pair(open, close, options) {
  const opened = await record(open, options), closed = await record(close, options);
  const findings = [...opened.findings.map(f => `open ${f}`), ...closed.findings.map(f => `close ${f}`)];
  if (opened.end && closed.end > opened.end * 0.85) findings.push(`exit: closing runs ${closed.end}ms and opening ${opened.end}ms: make the exit 20-30% shorter`);
  return { open: opened, close: closed, findings };
}

let frozen = [];
async function freeze(trigger, ms) {
  release();
  frozen = (await start(trigger)).animations;
  for (const animation of frozen) animation.currentTime = Math.min(ms, timingOf(animation).end);
  return frozen.map(describe);
}
function release() { for (const animation of frozen) animation.finish(); frozen = []; }

// watch/stop: the hover test. Between them move the real pointer (the computer tool's hover); a hover
// dispatched from script never matches :hover.
let watching = null, pathCut = 0;
// The elements a hover can change: controls, plus every element a :hover rule selects.
const hoverables = (root, nPerKind = 3) => {
  const selectors = ['a[href]', 'button', 'input', 'select', 'textarea', 'label', 'summary', '[role=button]', '[role=option]', '[role=tab]', '[tabindex]:not([tabindex="-1"])'];
  const visit = rules => { for (const rule of rules) {
    if (rule.cssRules) visit(rule.cssRules);
    if (rule.selectorText?.includes(':hover')) for (const part of rule.selectorText.split(',')) if (part.includes(':hover')) selectors.push(part.slice(0, part.indexOf(':hover')).replace(/[\s>+~]+$/, '') || '*');
  } };
  for (const sheet of document.styleSheets) { try { visit(sheet.cssRules); } catch {} }
  const elements = new Set();
  for (const selector of new Set(selectors)) { try { root.querySelectorAll(selector).forEach(el => elements.add(el)); } catch {} }
  // A container over half the viewport is no hover target: its children are. Inside a hover target only controls
  // add one: the pointer reaches the rest by hovering the target.
  const shown = [...elements].filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.width * r.height < innerWidth * innerHeight / 2 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; });
  const isControl = el => el.matches(selectors.slice(0, 11).join(','));
  // Elements of one kind (tag and classes) share their hover rules: three of each cover the kind.
  const nByKind = new Map();
  return shown.filter(el => isControl(el) || !shown.some(other => other !== el && other.contains(el))).filter(el => {
    const kind = `${el.tagName}.${[...el.classList].sort().join('.')}`;
    nByKind.set(kind, (nByKind.get(kind) ?? 0) + 1);
    return nByKind.get(kind) <= nPerKind;
  });
};
// The hover path, in the screenshot's coordinate frame: per element, the gap before it, inside each side and the
// center, where the pointer rests 0.5 s so a hover loop has time to show.
function hoverPath(elements, frameWidth) {
  const k = frameWidth / innerWidth, inView = ([x, y]) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight;
  const sorted = elements.map(el => [el, el.getBoundingClientRect()]).sort(([, a], [, b]) => a.top - b.top || a.left - b.left);
  const points = sorted.flatMap(([el, r]) => {
    const cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2;
    return [[r.left - 4, cy], [r.left + 2, cy], [cx, r.top + 2], [cx, cy, 0.5], [cx, r.bottom - 2], [r.right - 2, cy]].filter(inView).map(([x, y, restSeconds]) => [Math.round(x * k), Math.round(y * k), label(el), ...(restSeconds ? [restSeconds] : [])]);
  });
  const seen = new Set(), unique = points.filter(([x, y]) => { const key = `${x},${y}`; return !seen.has(key) && seen.add(key); });
  pathCut = Math.max(0, unique.length - 600);
  return [...unique.slice(0, 600), [1, 1, 'out']];
}
const lookProperties = ['backgroundColor', 'backgroundImage', 'color', 'borderTopColor', 'borderRightColor', 'borderBottomColor', 'borderLeftColor', 'outlineStyle', 'outlineColor', 'boxShadow', 'opacity', 'transform'];
const lookOf = el => { const s = getComputedStyle(el); return lookProperties.map(property => s[property]).join('|'); };
const distanceTo = ([x, y], r) => Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom));
function watch({ root = document.body, frameWidth = innerWidth } = {}) {
  const watched = [...root.querySelectorAll('*')].filter(el => !el.ownerSVGElement && el.getBoundingClientRect().width > 0).slice(0, 2000);
  const first = rectsOf(watched), changes = watched.map(() => 0), entries = new Map();
  let last = first, isRunning = true;
  // flicker: the same element entered again with the pointer standing still.
  const onEnter = event => { const key = `${Math.round(event.clientX)},${Math.round(event.clientY)}`, counts = entries.get(event.target) ?? new Map(); counts.set(key, (counts.get(key) ?? 0) + 1); entries.set(event.target, counts); };
  document.addEventListener('pointerover', onEnter, true);
  const sample = () => {
    if (!isRunning) return;
    const rects = rectsOf(watched);
    rects.forEach((rect, i) => { if (rect.some((v, k) => Math.abs(v - last[i][k]) > 0.5)) changes[i]++; });
    last = rects;
    requestAnimationFrame(sample);
  };
  requestAnimationFrame(sample);
  // look and stray: the end state of every hover target after each pointer move, transitions skipped.
  const targets = hoverables(root, Infinity), freezer = document.createElement('style');
  freezer.textContent = '*, *::before, *::after { transition: none !important; }';
  const looksOf = () => { document.head.append(freezer); const looks = targets.map(lookOf); freezer.remove(); return looks; };
  const baseline = looksOf(), samples = [];
  // A sample is taken 20 ms after a move, unless a later move has begun: the page has caught up and the pointer is still there.
  // A timer, not a frame: a pane in the background gets no animation frames.
  let nOfMoves = 0;
  const onMove = event => { const point = [event.clientX, event.clientY], move = ++nOfMoves; setTimeout(() => { if (isRunning && move === nOfMoves) samples.push({ point, rects: targets.map(el => el.getBoundingClientRect()), looks: looksOf() }); }, 20); };
  document.addEventListener('pointermove', onMove, true);
  watching = { watched, first, changes, entries, targets, baseline, samples, end: () => { isRunning = false; document.removeEventListener('pointerover', onEnter, true); document.removeEventListener('pointermove', onMove, true); } };
  return hoverPath(hoverables(root), frameWidth);
}
function stop() {
  if (!watching) return ['watch: call uiMotion.watch() first'];
  const { watched, first, changes, entries, targets, baseline, samples, end } = watching;
  end(); watching = null;
  const findings = pathCut ? [`path: ${pathCut} points were cut: watch a smaller root`] : [];
  for (const [el, counts] of entries) { const n = Math.max(...counts.values()); if (n > 1) findings.push(`flicker: the pointer entered ${label(el)} ${n} times without moving: the hover hides or moves what is under the pointer`); }
  if (!samples.length) findings.push('look: no pointer move was seen: hover with the computer tool, not from script');
  targets.forEach((el, i) => {
    const inside = samples.filter(sample => distanceTo(sample.point, sample.rects[i]) === 0);
    const nOfLooks = new Set(inside.map(sample => sample.looks[i])).size;
    if (nOfLooks > 1) findings.push(`look: ${label(el)} looks ${nOfLooks} ways while the pointer is inside it: one element has one hover state wherever the pointer sits on it`);
    // Its looks with the pointer far away (selected, unselected) are its own states, not the pointer's.
    const ownLooks = new Set([baseline[i], ...samples.filter(sample => distanceTo(sample.point, sample.rects[i]) > 8).map(sample => sample.looks[i]), ...inside.map(sample => sample.looks[i])]);
    const stray = samples.find(sample => { const d = distanceTo(sample.point, sample.rects[i]); return d > 0 && d <= 8 && !ownLooks.has(sample.looks[i]); });
    if (stray) findings.push(`stray: ${label(el)} changes look with the pointer ${Math.round(distanceTo(stray.point, stray.rects[i]))}px outside it: the pointer gives it a look outside it that it never has under the pointer`);
  });
  const final = rectsOf(watched);
  const moved = watched.filter((el, i) => changes[i] > 0);
  for (const el of moved.filter(el => !moved.some(other => other !== el && other.contains(el))).slice(0, 8)) {
    const i = watched.indexOf(el), isBack = final[i].every((v, k) => Math.abs(v - first[i][k]) <= 0.5);
    findings.push(`${isBack ? 'jitter' : 'shift'}: ${label(el)} changed its box in ${changes[i]} frames under the pointer${isBack ? ' and came back' : ''}: a hover changes color or opacity, never the layout (when the hover shows other content on purpose, keep that content's box fixed)`);
  }
  return findings;
}

// watchDrag/stopDrag: the drag test. Between them drag the object with the computer tool; on every pointermove the
// object's offset from the pointer, along each axis it moves on, must stay where it was grabbed.
let dragging = null;
function watchDrag(el) {
  stopDrag();
  const samples = [];
  let grab = null, hasMoved = false;
  // Read the element after the page has drawn the frame: after every requestAnimationFrame callback of that frame,
  // so a drag written on the next frame counts as keeping up. A timer stands in when the pane gets no frames.
  const afterFrame = read => { let isDone = false; const run = () => { if (!isDone) { isDone = true; setTimeout(read, 0); } }; requestAnimationFrame(run); setTimeout(run, 100); };
  const onDown = event => {
    if (!el.contains(event.target)) return;
    const r = el.getBoundingClientRect(), { clientX, clientY } = event;
    grab = { x: clientX - r.left, y: clientY - r.top };
    hasMoved = false;
    samples.push({ x: 0, y: 0, left: r.left, top: r.top });
    // An object that jumps under the pointer on press (a slider thumb) is grabbed where it lands.
    afterFrame(() => { if (grab && !hasMoved) { const landed = el.getBoundingClientRect(); grab = { x: clientX - landed.left, y: clientY - landed.top }; } });
  };
  const onMove = event => { if (!grab) return; hasMoved = true; const { clientX, clientY } = event, offset = grab; afterFrame(() => { const r = el.getBoundingClientRect(); samples.push({ x: clientX - r.left - offset.x, y: clientY - r.top - offset.y, left: r.left, top: r.top }); }); };
  const onUp = () => { grab = null; };
  addEventListener('pointerdown', onDown, true); addEventListener('pointermove', onMove, true); addEventListener('pointerup', onUp, true);
  dragging = { el, samples, remove: () => { removeEventListener('pointerdown', onDown, true); removeEventListener('pointermove', onMove, true); removeEventListener('pointerup', onUp, true); } };
  return `watching ${label(el)}: drag it now`;
}
function stopDrag() {
  if (!dragging) return [];
  const { el, samples, remove } = dragging;
  remove(); dragging = null;
  if (samples.length < 2) return [`drag: no drag of ${label(el)} recorded: press on the object itself and drag it`];
  const findings = [];
  for (const [axis, edge] of [['x', 'left'], ['y', 'top']]) {
    const span = Math.max(...samples.map(s => s[edge])) - Math.min(...samples.map(s => s[edge]));
    if (span < 2) continue;
    const drift = Math.max(...samples.map(s => Math.abs(s[axis])));
    if (drift > 4) findings.push(`drift: ${label(el)} falls up to ${round(drift)}px behind the pointer on ${axis} (fine only past a bound, where it stretches)`);
  }
  return findings;
}

return { lint, record, pair, freeze, release, watch, stop, watchDrag, stopDrag };
})();
'uiMotion ready';
