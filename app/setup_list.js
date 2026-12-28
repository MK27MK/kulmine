// The parts of kulmine on the Settings screen: the next step on top, then the project's parts and the user's, each with its state
// and its action. The states and the words come from `setup.py`, the source of the row above the prompt and of the terminal too.
import {escapeHtml, iconHTML, rich} from "/actions.js";
import {plural} from "/tree.js";

const OWNERS = [
  {owner: "project", title: "The project's", whose: "In git, for everyone who works on it", icon: "people"},
  {owner: "user", title: "Yours", whose: "On this computer only", icon: "person"},
];
/** The word a screen reader says for the circle of a state, and the icon in it. */
const MARK_BY_STATUS = {
  ready: {word: "Ready", icon: "check"},
  written: {word: "Written, waiting for you"},
  missing: {word: "To set up"},
  skipped: {word: "Skipped", icon: "dash"},
};

/** The control of an action: a link to a screen of the app, or to Claude Code with the request in its prompt. */
function actionHTML({words, screen, link, request}, className, subject = "") {
  if (!words) return "";
  return `<a class="btn ${className}" href="${escapeHtml(screen || link)}"${request ? ` data-request="${escapeHtml(request)}"` : ""}` +
    `${subject && ` aria-label="${escapeHtml(`${words}: ${subject}`)}"`}>${escapeHtml(words)}</a>`;
}

const skipHTML = key => `<button type="button" class="btn quiet" data-skip="${key}">Skip</button>`;

function cardHTML({name, benefit, reason = "", action, key}, stepCount) {
  const hint = action.request ? `<p class="or">or type <code>${escapeHtml(action.request)}</code> in Claude Code</p>` : "";
  return `<section class="next-step" aria-label="${stepCount}"><p class="step-count">${stepCount}</p><h2>${escapeHtml(name)}</h2><p>${rich([reason, benefit].filter(Boolean).join(" "))}</p>
    <div class="buttons">${actionHTML(action, "primary")}${skipHTML(key)}${hint}</div></section>`;
}

/** The next step, or a part worth setting up in this project once no step is left. */
function nextHTML({next, suggestion}) {
  if (next) return cardHTML(next, next.n_of_steps_left === 1 ? "Last step" : `${next.n_of_steps_left} steps left`);
  return suggestion ? cardHTML(suggestion, "Suggested for this project") : "";
}

function partHTML({key, name, benefit, status, detail, action, is_skipped: isSkipped}) {
  const {word, icon} = MARK_BY_STATUS[status], isDone = status === "ready", isSet = isDone || status === "written";
  const explanation = isSet ? detail : isSkipped ? `Skipped. ${benefit}` : benefit;
  return `<div class="part to-set-up" data-part="${key}"><span class="mark-of-state is-${status}" role="img" aria-label="${word}">${icon ? iconHTML(icon) : ""}</span>
    <div><h3>${escapeHtml(name)}</h3><p>${rich(explanation)}</p></div><div class="control">${actionHTML(action, isDone || isSkipped ? "quiet" : "", name)}</div></div>`;
}

/** The project files the forms changed: the user's colleagues get them after a commit. */
function uncommittedHTML({files, request, link}) {
  if (!files.length) return "";
  const names = files.map(file => `\`${file}\``).join(", ");
  return `<div class="part to-set-up"><span></span><div><h3>${plural(files.length, "file")} to commit</h3><p>${rich(names)}</p></div>
    <div class="control">${actionHTML({words: "Commit", link, request}, "", plural(files.length, "file"))}</div></div>`;
}

export function setupHTML(setup) {
  const groups = OWNERS.map(({owner, title, whose, icon}) => {
    const parts = setup.parts.filter(part => part.owner === owner && MARK_BY_STATUS[part.status]);
    return parts.length ? `<section aria-label="${title}"><h2>${iconHTML(icon)}${title}</h2><p class="whose">${whose}</p>
      <div class="parts">${parts.map(partHTML).join("")}${owner === "project" ? uncommittedHTML(setup.uncommitted) : ""}</div></section>` : "";
  });
  return nextHTML(setup) + groups.join("");
}
