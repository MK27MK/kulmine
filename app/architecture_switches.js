// The switches of the map: one for each piece of kulmine, for each part and for each layer, and the two buttons for all of it. A card
// beside the control under the pointer tells what each of its states does, and from when a change counts. A press changes the
// project's choice at once, and the toast tells the change with its Undo. A finger has no way to rest on a control, so its first tap
// opens the card and the next one changes the choice. `hooks/switches.py` holds the rules of the switches.
import {plainName} from "/architecture_rows.js";
import {$, all, freeArea, isByTouch, page, state} from "/architecture_state.js";
import {escapeHtml, iconHTML, rich} from "/actions.js";
import {post, toast} from "/shared.js";
import {plural} from "/tree.js";

const ALL = "all";
const MOST_NAMES = 4;
const card = $("#card");
// A tap on the card leaves the focus on its control, which would otherwise close it.
card.addEventListener("mousedown", event => event.preventDefault());

/** The names in a sentence: `a, b and c`. A long list becomes a count. */
function listed(names, most = MOST_NAMES) {
  if (names.length > most) return plural(names.length, "piece");
  return [names.slice(0, -1).join(", "), names.at(-1)].filter(Boolean).join(" and ");
}

const piecesOf = parts => parts.flatMap(part => part.pieces.filter(piece => piece.switch));
/** The parts of kulmine, without the ones of the open project. */
const kulmineParts = () => state.layers.filter(layer => !layer.is_project).flatMap(layer => layer.parts);

/** What a switch turns on and off: its `name`, the `says` of its On, and its pieces. */
export function subjectOf(key) {
  if (key === ALL) return {key, name: "all of kulmine", switch: state.switch, pieces: piecesOf(kulmineParts()), says: "Every piece runs, by its own switch."};
  const layer = state.layers.find(candidate => candidate.switch?.key === key);
  if (layer) return {key, name: layer.name, switch: layer.switch, pieces: piecesOf(layer.parts), says: layer.summary};
  const part = kulmineParts().find(candidate => candidate.switch.key === key);
  if (part) return {key, name: part.name, switch: part.switch, pieces: piecesOf([part]), says: part.summary};
  const {piece} = state.placeById.get(key);
  return {key, name: plainName(piece), switch: piece.switch, pieces: [piece], says: piece.says};
}

/** The name of a piece in a sentence: the one of its part, when the part has no other. */
const nameOf = piece => piece.switch.key === piece.id ? plainName(piece) : subjectOf(piece.switch.key).name;
const isOn = ({switch: ownSwitch, pieces}) => pieces.length === 1 ? !pieces[0].is_off : ownSwitch.is_on;
/** The pieces that differ from the switch of their group. */
const exceptionsOf = subject => subject.pieces.length > 1 ? subject.pieces.filter(piece => piece.is_off === isOn(subject)) : [];

// ---- The controls.
export function switchHTML(key) {
  const subject = subjectOf(key), exceptions = exceptionsOf(subject), {variable} = subject.switch;
  return `${exceptions.length ? `<span class="exceptions">${exceptions.length} ${isOn(subject) ? "off" : "on"}</span>` : ""}<button type="button" class="switch" role="switch"
    data-switch="${escapeHtml(key)}" aria-label="${escapeHtml(subject.name)}" aria-checked="${isOn(subject)}"${variable ? ' aria-disabled="true"' : ""}></button>`;
}

/** The button of a part with more to choose than on and off: a press goes to the next option. */
const settingHTML = ({name, setting}) => {
  const {label} = setting.options.find(({option}) => option === setting.option);
  return `<button type="button" class="state" data-setting="${setting.key}" aria-label="${escapeHtml(`${name}: ${label}`)}">${escapeHtml(label)}</button>`;
};

/** The controls of a part, none for a part of the open project. */
export const partControls = part => part.switch ? `${part.setting && part.switch.is_on ? settingHTML(part) : ""}${switchHTML(part.switch.key)}` : "";

/** The control of a piece: its switch, or the reason of a piece without one. Under its part (`isUnderPart`), the one piece of a part
 * leaves the work to the switch over it. */
export function pieceControl(piece, isUnderPart) {
  if (piece.always_on) return `<button type="button" class="state" data-fixed="${escapeHtml(piece.id)}" aria-disabled="true">Always on</button>`;
  return piece.switch && !(isUnderPart && piece.switch.key !== piece.id) ? switchHTML(piece.switch.key) : "";
}

/** The pieces the project disabled, or the reason why its choices can't be read; "" while everything is on. */
export function leadHTML() {
  const {pieces} = subjectOf(ALL), offPieces = pieces.filter(piece => piece.is_off);
  if (state.problem) return `${rich(state.problem)} Until then everything is on.`;
  return offPieces.length && `Off in <b>${escapeHtml(state.project)}</b>: ${escapeHtml(offPieces.length > MOST_NAMES ? `${offPieces.length} of ${pieces.length} pieces` : listed(offPieces.map(nameOf)))}.`;
}

/** The buttons that change all of kulmine. */
export function allSwitchesHTML() {
  const {pieces} = subjectOf(ALL), canEnable = pieces.some(piece => piece.is_off), canDisable = pieces.some(piece => !piece.is_off && !piece.switch.is_protection);
  const button = (act, name, isUseful) => `<button type="button" class="btn" data-all="${act}"${isUseful && !state.problem ? "" : ' aria-disabled="true"'}>${name}</button>`;
  return button("off", "Disable all", canDisable) + button("on", "Enable all", canEnable);
}

// ---- The card of a control: its states, the current one marked, and the time from which a change counts.
const effectOf = id => state.effects.find(effect => effect.id === id);
/** The time from which a piece follows a change, an id of `state.effects`. The session holds back a disabled skill by itself, and learns
 * of one that comes back with the user's next message. */
const effectIdOf = ({effect}, isTurnedOn) => isTurnedOn && effectOf(effect).when_on || effect;
const optionHTML = (label, says, isCurrent) => `<div${isCurrent ? ' class="is-current"' : ""}><dt>${isCurrent ? iconHTML("check") : ""}<span class="unseen">${isCurrent ? "Now: " : ""}</span>${escapeHtml(label)}</dt><dd>${rich(says)}</dd></div>`;
const noteHTML = words => words ? `<p>${rich(words)}</p>` : "";

/** The times from which these pieces go on or off, the soonest first. */
function whenWords(pieces, isTurnedOn) {
  const effectIds = pieces.map(piece => effectIdOf(piece, isTurnedOn)), effects = state.effects.filter(({id}) => effectIds.includes(id));
  if (effects.length === 1) return effects[0].says;
  const counts = effects.map(({id, from}, position) => {
    const nOfPieces = effectIds.filter(effectId => effectId === id).length;
    return `${position ? nOfPieces : plural(nOfPieces, "piece")} ${from}`;
  });
  return `${listed(counts, Infinity)}${effects.at(-1).id === "start" ? "" : ", in open sessions too"}.`;
}

/** The words on the change a press makes: its `aim`, such as "for Off", and the time from which it counts. */
const pressHTML = (aim, words) => `<p class="when">${isByTouch() ? "Tap again" : "Press"} ${escapeHtml(aim)}: ${rich(words[0].toLowerCase() + words.slice(1))}</p>`;

/** The words on a state that comes from elsewhere: the environment, a group, or the skill a file needs. */
function causeWords({key, switch: {off_with: cause, variable}}) {
  if (variable) return `Off in every project: the environment variable \`${variable}\` is \`off\`.`;
  if (!cause || cause === key) return "";
  const name = cause === ALL ? "all of kulmine" : subjectOf(cause).name;
  return key.startsWith("skills/") && cause.endsWith("/SKILL.md") ? `Off with ${name}, the skill that leads the agent to it. Enabled here, both come back.`
    : `Off with ${name}. Enabled here, it comes back alone.`;
}

function switchCard(key) {
  const subject = subjectOf(key), {pieces} = subject, isGroup = pieces.length > 1, protections = isGroup ? pieces.filter(piece => piece.switch.is_protection) : [];
  const exceptions = exceptionsOf(subject).filter(piece => !protections.includes(piece) || isOn(subject));
  const followers = subjectOf(ALL).pieces.filter(piece => subject.switch.followers.includes(piece.file));
  const offSays = isGroup ? `Its ${pieces.length - protections.length} pieces stop.${protections.length ? ` ${listed(protections.map(nameOf))}, a protection, ${protections.length > 1 ? "stay" : "stays"} on.` : ""}`
    : pieces[0].off_says;
  const alsoSays = followers.length ? ` ${listed(followers.map(nameOf))} ${followers.length > 1 ? "stop" : "stops"} too.` : "";
  const changingPieces = [...pieces.filter(piece => !protections.includes(piece) || piece.is_off), ...followers];
  return `<dl>${optionHTML("On", subject.says, isOn(subject))}${optionHTML("Off", offSays + alsoSays, !isOn(subject))}</dl>
    ${noteHTML(exceptions.length ? `${listed(exceptions.map(nameOf))} ${exceptions.length > 1 ? "are" : "is"} ${isOn(subject) ? "off already" : "still on"}.` : "")}${noteHTML(causeWords(subject))}
    ${subject.switch.variable ? "" : pressHTML(isOn(subject) ? "for Off" : "for On", whenWords(changingPieces, !isOn(subject)))}`;
}

function allCard(act) {
  const {pieces} = subjectOf(ALL), offPieces = pieces.filter(piece => piece.is_off), protections = pieces.filter(piece => piece.switch.is_protection && !piece.is_off);
  if (act === "off") {
    const stoppedPieces = pieces.filter(piece => !piece.is_off && !piece.switch.is_protection);
    return `<p>${stoppedPieces.length ? `Stops the ${plural(stoppedPieces.length, "piece")} that ${stoppedPieces.length > 1 ? "are" : "is"} on in ${escapeHtml(state.project)}.` : "Every other piece is off already."}
      ${protections.length ? `${escapeHtml(listed(protections.map(nameOf)))} ${protections.length > 1 ? "are protections and stay" : "is a protection and stays"} on: disable each with its own switch.` : ""}</p>
      ${stoppedPieces.length ? pressHTML("to disable them", whenWords(stoppedPieces, false)) : ""}`;
  }
  if (!offPieces.length) return "<p>Every piece is on already.</p>";
  const keptPieces = offPieces.filter(piece => state.staysOff.includes(piece.file));
  return `<p>${state.switch.is_on ? `Turns on ${escapeHtml(listed(offPieces.map(nameOf)))}.` : `Brings every piece back as it was.${keptPieces.length ? ` ${escapeHtml(listed(keptPieces.map(nameOf)))} ${
    keptPieces.length > 1 ? "stay" : "stays"} off until you press again.` : ""}`}</p>
    ${pressHTML("to enable them", whenWords(offPieces, true))}`;
}

/** The option a press on the button of a part goes to. */
const nextOption = ({options, option: current}) => options[(options.findIndex(({option}) => option === current) + 1) % options.length];

function settingCard(key) {
  const {setting, pieces} = kulmineParts().find(part => part.setting?.key === key), {says} = effectOf(pieces[0].effect);
  return `<dl>${setting.options.map(({option, label, description}) => optionHTML(label, description, option === setting.option)).join("")}</dl>
    ${pressHTML(`for ${nextOption(setting).label}`, says)}`;
}

function cardHTML({dataset}) {
  if (dataset.switch) return switchCard(dataset.switch);
  if (dataset.setting) return settingCard(dataset.setting);
  return dataset.all ? allCard(dataset.all) : `<p>${rich(state.placeById.get(dataset.fixed).piece.always_on)}</p>`;
}

const CONTROL = "[data-switch], [data-setting], [data-all], [data-fixed]";
export const controlAt = target => target?.closest?.(CONTROL);
const selectorOf = ({dataset}) => ["switch", "setting", "all", "fixed"].filter(name => dataset[name]).map(name => `[data-${name}="${CSS.escape(dataset[name])}"]`)[0];

/** `side` is the one of the control the card stands on, "under" or "over", "" for a card that has just opened. */
let shownControl = null, side = "", waiting = 0, isRedrawn = false;
export const isCardShown = () => Boolean(shownControl);

/** Puts the card under its control, or over it, inside the part of the window the map has for itself, clear of the toast. Before a
 * press the card leaves room for the toast that follows, and after it stays on its side of the control while it fits there. */
function placeCard() {
  const box = shownControl.getBoundingClientRect(), area = freeArea(), {offsetWidth: width, offsetHeight: height} = card, gapPx = 8, toastRoomPx = 88;
  const left = Math.max(area.left, Math.min(box.right - width + 8, area.right - width)), toastBox = $(".k-ui-toast:not(:empty)")?.getBoundingClientRect();
  const isClearOfToast = !toastBox || toastBox.right <= left || toastBox.left >= left + width, end = isClearOfToast ? area.bottom : Math.min(area.bottom, toastBox.top - gapPx);
  // A control at the foot of the window may lie beside the dock or under the toast: the card over it ends above them.
  const start = box.bottom + gapPx, endOver = Math.min(box.top - gapPx, end);
  const roomUnder = (toastBox ? end : end - toastRoomPx) - start, roomOver = endOver - area.top, fits = {under: height <= roomUnder, over: height <= roomOver};
  if (!fits[side]) side = fits.under || !fits.over && roomUnder >= roomOver ? "under" : "over";
  card.style.left = `${left}px`;
  card.style.top = `${side === "under" ? start : endOver - height}px`;
}

export function showCard(control, earlierSide = "") {
  clearTimeout(waiting);
  if (shownControl !== control) hideCard();
  shownControl = control;
  side ||= earlierSide;
  card.innerHTML = cardHTML(control);
  card.hidden = false;
  control.setAttribute("aria-describedby", "card");
  placeCard();
}

export function hideCard() {
  clearTimeout(waiting);
  if (!shownControl) return;
  shownControl.removeAttribute("aria-describedby");
  shownControl = null;
  side = "";
  card.hidden = true;
}

/** Hides the card once the user moves the page. It stays beside the control the keyboard reached, which scrolls into view on its own,
 * and through a redraw, after which the browser scrolls to hold the page still. */
export function scrollCard() {
  if (shownControl && (isRedrawn || shownControl.matches(":focus-visible"))) placeCard();
  else hideCard();
}

/** Hides the card as the pointer goes down elsewhere. */
export function leaveCard(target) {
  if (!target.closest?.("#card") && controlAt(target) !== shownControl) hideCard();
}

/** Follows the pointer: the card opens on a control it rests on, and at once while another card is open. */
export function pointAtControl(target) {
  const control = controlAt(target);
  if (control === shownControl) return clearTimeout(waiting);
  clearTimeout(waiting);
  waiting = control ? setTimeout(showCard, shownControl ? 0 : 150, control) : setTimeout(hideCard, 80);
}

/** Redraws the map with `draw`, and shows the card again on the control that took the place of its own. */
export function keepCard(draw) {
  const selector = shownControl && selectorOf(shownControl), earlierSide = side;
  draw();
  isRedrawn = true;
  // The scroll that follows the redraw comes with the next frame.
  requestAnimationFrame(() => requestAnimationFrame(() => { isRedrawn = false; }));
  const control = selector && all(selector, page).find(candidate => candidate.checkVisibility());
  if (control) showCard(control, earlierSide);
  else hideCard();
}

// ---- The changes.
/** The words that tell a change of a switch in the history, and the ones of its toast, from the map after it. `wasOn` holds the pieces
 * that were on before. */
function changeWords(key, isTurnedOn, wasOn) {
  const {name, pieces} = subjectOf(key), {pieces: allPieces} = subjectOf(ALL), changedPieces = allPieces.filter(piece => piece.is_off === wasOn.has(piece.id));
  const effects = state.effects.filter(({id}) => changedPieces.some(piece => effectIdOf(piece, isTurnedOn) === id));
  const leftPieces = pieces.length > 1 ? pieces.filter(piece => piece.is_off === isTurnedOn) : [];
  // A file goes with its skill, and some pieces with a part beside their own.
  const otherPieces = changedPieces.filter(piece => !pieces.includes(piece));
  const label = `${isTurnedOn ? "Enabled" : "Disabled"} ${name}${otherPieces.length ? ` with ${listed(otherPieces.map(nameOf))}` : ""}`;
  return {label, words: `${label}${effects.length ? `, ${effects.length > 1 ? "in full " : ""}${effects.at(-1).from}` : ""}.` + `${leftPieces.length ? ` ${listed(leftPieces.map(nameOf))} ${leftPieces.length > 1 ? "stay" : "stays"} ${isTurnedOn ? "off, as before" : "on"}.` : ""}`};
}

/** The user's changes of the switches. `changes` keeps them for Undo (`changes.js`), and `takeMap(map)` draws the new map, or with null
 * the one on the screen again. */
export class SwitchChanges {
  constructor({changes, takeMap}) { Object.assign(this, {changes, takeMap}); }

  /** Sends a change and keeps it in the history. `wordsOf()` gives its `label` there and the `words` of its toast, once the new map is
   * on the screen. */
  send(body, wordsOf) {
    return this.changes.runNext(async () => {
      let earlierChoices, laterChoices;
      const write = async change => {
        const {map, earlier} = await post("/api/switches", change);
        this.takeMap(map);
        return earlier;
      };
      try { earlierChoices = await write(body); }
      catch (error) {
        // The switch showed the new state from the press.
        this.takeMap(null);
        throw error;
      }
      const {label, words} = wordsOf();
      this.changes.keep({label, path: "", key: "",
        takeBack: async () => { laterChoices = await write({choices: earlierChoices}); },
        run: async () => { earlierChoices = await write({choices: laterChoices}); }});
      toast(words, () => this.changes.undo());
      if (shownControl) placeCard();
    });
  }

  turn(key, isTurnedOn) {
    const wasOn = new Set(subjectOf(ALL).pieces.filter(piece => !piece.is_off).map(({id}) => id));
    return this.send({key, is_on: isTurnedOn}, () => changeWords(key, isTurnedOn, wasOn));
  }

  choose(key) {
    const {name, setting, pieces} = kulmineParts().find(part => part.setting?.key === key), next = nextOption(setting);
    const label = `Set ${name} to ${next.label}`;
    return this.send({setting: key, option: next.option}, () => ({label, words: `${label}, ${effectOf(pieces[0].effect).from}.`}));
  }

  /** Answers a press on a control, whose card stays open on the new state. The first tap of a finger only opens the card. */
  press(control) {
    const isFirstTap = isByTouch() && control !== shownControl;
    showCard(control);
    if (isFirstTap || control.getAttribute("aria-disabled") === "true") return;
    if (control.dataset.setting) return this.choose(control.dataset.setting);
    if (control.dataset.all) return this.turn(ALL, control.dataset.all === "on");
    const isTurnedOn = control.getAttribute("aria-checked") !== "true";
    control.setAttribute("aria-checked", String(isTurnedOn));
    return this.turn(control.dataset.switch, isTurnedOn);
  }
}
