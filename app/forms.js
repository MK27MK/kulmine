// The pieces of the forms that set up a part of kulmine, on the Architecture screen and on the KB screen (knowledge base). Their
// styles are in `workspace.css`, under `.setup-form`.
import {escapeHtml, iconHTML, rich} from "/actions.js";

/** The rows of a choice. A form with one choice alone has its title as `label`, for a screen reader; a form with more shows the
 * `title` of each, with a `note`. Each option has a `value`, a `name`, a line of `details` and `isChecked`; `extraHTML` follows
 * its row. */
export function picksHTML({name, label = "", title = "", note = "", isMultiple = false, options}) {
  const type = isMultiple ? "checkbox" : "radio";
  const optionsMarkup = options.map(({value, name: optionName, details, isChecked, extraHTML = ""}) =>
    `<label><input type="${type}" name="${name}" value="${escapeHtml(value)}"${isChecked ? " checked" : ""}><b>${escapeHtml(optionName)}</b>` +
    `${details ? `<small>${escapeHtml(details)}</small>` : ""}</label>${extraHTML}`).join("");
  const legendMarkup = title && `<legend>${escapeHtml(title)}${note && `<small>${rich(note)}</small>`}</legend>`;
  return `<fieldset class="picks"${label && ` aria-label="${escapeHtml(label)}"`}>${legendMarkup}<div class="pick-rows">${optionsMarkup}</div></fieldset>`;
}

/** A field with its label. A secret shows as dots, and the browser keeps no copy of it. */
export const fieldHTML = ({name, label, isSecret = false, placeholder = ""}) => `<label><span>${escapeHtml(label)}</span>` +
  `<input type="${isSecret ? "password" : "text"}" name="${name}" placeholder="${escapeHtml(placeholder)}" autocomplete="off" autocapitalize="off" spellcheck="false" required></label>`;

/** A line under the fields, with the icon of its subject. */
export const hintHTML = (icon, text) => `<p class="hint">${iconHTML(icon)}<span>${rich(text)}</span></p>`;

/** The whole form: its `body` and its `buttons` are HTML, and the text may hold `code`. */
export const formHTML = ({stepCount = "", title, text, body = "", buttons}) => `<form class="setup-form"><div class="intro">` +
  `${stepCount && `<p class="step-count">${stepCount}</p>`}<h1 tabindex="-1">${escapeHtml(title)}</h1><p>${rich(text)}</p></div>${body}` +
  `<p role="alert"></p><div class="buttons">${buttons}</div></form>`;

export const submitHTML = words => `<button type="submit" class="btn primary">${escapeHtml(words)}</button>`;
export const quietHTML = (words, act) => `<button type="button" class="btn quiet" data-act="${act}">${escapeHtml(words)}</button>`;

/** Runs `act` on each submit, one at a time, and shows the failure reason in the form until the user changes an answer. */
export function onSubmit(form, act) {
  const alertElement = form.querySelector("[role=alert]");
  form.addEventListener("input", () => { alertElement.textContent = ""; });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (form.ariaBusy === "true") return;
    form.ariaBusy = "true";
    alertElement.textContent = "";
    try { await act(new FormData(form)); }
    catch (error) { alertElement.innerHTML = rich(error.message); }
    finally { form.ariaBusy = "false"; }
  });
}
