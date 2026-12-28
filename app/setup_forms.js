// The forms of the Settings screen, each open at its own address: `#linear`, `#linear_sign_in`, `#languages`, `#private_words` and
// `#desktop`. A form asks one thing at a time, and keeps the typed text until the server accepts it.
import {escapeHtml, iconHTML} from "/actions.js";
import {fieldHTML, formHTML, hintHTML, onSubmit, picksHTML, quietHTML, submitHTML} from "/forms.js";
import {post, read} from "/shared.js";

const DESKTOP_POLL_MS = 1500;

/** Draws one form or one step of it in `element`, and gives the focus to its title or to its first empty field. `actByName` holds
 * the handler of each button with a `data-act`. */
function drawStep(element, content, {send, actByName = {}, isTyping = false}) {
  element.innerHTML = formHTML(content);
  const form = element.querySelector("form");
  onSubmit(form, send);
  // A link opens its page before the next step takes its place.
  for (const button of form.querySelectorAll("[data-act]")) button.addEventListener("click", () => { setTimeout(actByName[button.dataset.act]); });
  form.querySelector(isTyping ? "input" : "h1").focus();
  return form;
}

/** A link to a page of Linear's, which opens beside the app, and the step after it. */
const linearLinkHTML = address => `<a class="btn primary" href="${escapeHtml(address)}" target="_blank" rel="noopener" data-act="paste">Open Linear</a>`;

const REOPEN_HINT = hintHTML("later", "A session of Claude Code already open reaches Linear after you reopen it.");

/** The first two of `n_of_steps` steps, which give this computer a credential of Linear: a user for the agent, or a key of the
 * user's own. `send(typed)` takes the credential, and `lastHint` follows its fields. */
function askCredential(element, {address, isAgentUser, n_of_steps, lastHint = "", send, onOther, title, text}) {
  const open = () => drawStep(element, {stepCount: `1 of ${n_of_steps}`, title, text, buttons: linearLinkHTML(address) +
    quietHTML(isAgentUser ? "Write as me instead" : "Give the agent its own user", "other"),
    body: hintHTML("open", isAgentUser ? "Linear opens with the form filled in. A workspace admin presses Create there and comes back with the client ID and the client secret."
      : "Linear opens on the page of your personal API keys. Create one, then come back with it.")},
  {send: () => {}, actByName: {paste, other: onOther}});
  const paste = () => drawStep(element, {stepCount: `2 of ${n_of_steps}`, title: isAgentUser ? "Paste the two codes" : "Paste the key",
    text: isAgentUser ? "They are on the page Linear shows after Create." : "Linear shows it once, right after you create it.",
    body: `<div class="fields">${isAgentUser ? fieldHTML({name: "client_id", label: "Client ID"}) + fieldHTML({name: "client_secret", label: "Client secret", isSecret: true})
      : fieldHTML({name: "key", label: "Personal API key", isSecret: true})}</div>${hintHTML("lock", `${isAgentUser ? "They stay" : "It stays"} on this computer, out of the chat and out of git.`)}${lastHint}`,
    buttons: submitHTML(isAgentUser ? "Check the codes" : "Check the key") + quietHTML("Back", "back")},
  {send: typed => send(Object.fromEntries(typed)), actByName: {back: open}, isTyping: true});
  open();
}

const AGENT_USER = {isAgentUser: true, title: "Give the agent its own user in Linear",
  text: "The agent signs the issues it writes with its own name, so you tell them from yours. It takes no paid seat."};
const OWN_KEY = {isAgentUser: false, title: "Let the agent write as you",
  text: "The issues the agent writes carry your name, so Linear sends you no notification about them."};

function drawLinear(element, {setup, onDone}) {
  const {workspaces, tracker, new_app_url: newAppUrl, new_key_url: newKeyUrl} = setup.linear;
  const findTeams = async credential => chooseTeam(await post("/api/setup/linear/access", credential), credential.workspace ? "" : "3 of 3");
  const askWith = (identity, address, onOther) => askCredential(element, {...identity, address, n_of_steps: 3, send: findTeams, onOther});
  const asAgent = () => askWith(AGENT_USER, newAppUrl, asUser), asUser = () => askWith(OWN_KEY, newKeyUrl, asAgent);

  function chooseTeam({workspace, teams}, stepCount) {
    const isConnected = workspace === tracker.workspace && workspaces.includes(workspace);
    const current = teams.find(team => isConnected && team.key === tracker.team) ?? teams[0];
    drawStep(element, {stepCount, title: "Choose the team", text: `The issues of ${setup.project} go to one team of the workspace ${workspace}.`,
      body: picksHTML({name: "team", label: "Team", options: teams.map(team => ({value: team.key, name: team.name, isChecked: team === current,
        details: `Issues named ${team.key}-1, ${team.key}-2…`}))}) + (isConnected ? "" : REOPEN_HINT),
      buttons: submitHTML(isConnected ? "Save the team" : "Connect Linear")},
    {send: async picked => {
      const team = picked.get("team");
      onDone(await post("/api/setup/linear/connect", {workspace, team}), isConnected ? `Set the Linear team to ${team}` : "Connected Linear");
    }});
  }

  if (!workspaces.length) return asAgent();
  drawStep(element, {title: "Choose the workspace", text: tracker.workspace ? `${setup.project} keeps its issues in the workspace ${tracker.workspace}.`
    : "This computer already reaches a workspace of Linear from another project.",
    body: picksHTML({name: "workspace", label: "Workspace", options: [
      ...workspaces.map((name, place) => ({value: name, name, details: "No new sign-in", isChecked: tracker.workspace ? name === tracker.workspace : !place})),
      {value: "", name: "Another workspace", details: "You sign in to it next", isChecked: Boolean(tracker.workspace) && !workspaces.includes(tracker.workspace)}]}),
    buttons: submitHTML("Go on")},
  {send: async picked => picked.get("workspace") ? findTeams({workspace: picked.get("workspace")}) : asAgent()});
}

function drawLinearSignIn(element, {setup, onDone}) {
  const {tracker, new_app_url: newAppUrl, new_key_url: newKeyUrl} = setup.linear;
  // A project without a workspace needs its connection, which includes the sign-in.
  if (!tracker.workspace) return drawLinear(element, {setup, onDone});
  const signIn = async credential => onDone(await post("/api/setup/linear/sign-in", credential), "Signed in to Linear");
  const askWith = (identity, address, onOther) => askCredential(element, {...identity, address, n_of_steps: 2, lastHint: REOPEN_HINT, send: signIn, onOther,
    text: `${setup.project} keeps its issues in the workspace ${tracker.workspace}. ${identity.text}`});
  const asAgent = () => askWith(AGENT_USER, newAppUrl, asUser);
  const asUser = () => askWith({...OWN_KEY, title: "Sign in to Linear"}, newKeyUrl, asAgent);
  asUser();
}

function drawLanguages(element, {setup, onDone}) {
  const {chosen, names} = setup.languages;
  const selectHTML = (use, label, ownOption = "") => {
    const codes = [...new Set([...Object.keys(names), ...(chosen[use] === "adaptive" ? [] : [chosen[use]])])];
    return `<label><span>${label}</span><select name="${use}">${ownOption}${codes.map(code =>
      `<option value="${escapeHtml(code)}"${code === chosen[use] ? " selected" : ""}>${escapeHtml(names[code] ?? code)}</option>`).join("")}</select></label>`;
  };
  drawStep(element, {title: "Change the languages", text: "The agent writes each text in the language you set here.",
    body: `<div class="fields">${selectHTML("tracker", "Issues")}${selectHTML("work", "Code, docs and commits")}` +
      `${selectHTML("chat", "Chat and pages", `<option value="adaptive"${chosen.chat === "adaptive" ? " selected" : ""}>The language I write in</option>`)}</div>`,
    buttons: submitHTML("Save the languages")},
  {send: async picked => onDone(await post("/api/setup/languages", Object.fromEntries(picked)), "Changed the languages")});
}

async function drawPrivateWords(element, {onDone, isOpen}) {
  const intro = {title: "Choose the private names",
    text: "A push to a public repository stops when it would publish one of these names. Write the shortest form: \"Acme\" also stops \"Acme Lighting\"."};
  // GitHub takes seconds to name the user's repositories, so the form says at once what it waits for.
  element.innerHTML = formHTML({...intro, body: '<p class="empty" role="status">Looking for the names of your projects…</p>', buttons: ""});
  let known;
  try { known = await read("/api/setup/private-words"); }
  catch (error) { known = {words: [], suggestions: [], error}; }
  if (!isOpen()) return;
  if (known.error) return drawStep(element, {...intro, text: known.error.message, buttons: submitHTML("Try again")},
    {send: () => drawPrivateWords(element, {onDone, isOpen})});
  const options = [...known.words.map(word => ({value: word, name: word, details: "On your list", isChecked: true})),
    ...known.suggestions.map(({word, note, is_ticked: isTicked}) => ({value: word, name: word, details: note, isChecked: isTicked}))];
  drawStep(element, {...intro, body: `${options.length ? picksHTML({name: "word", label: "Names", isMultiple: true, options}) : ""}<div class="fields"><label><span>${options.length ? "Other names" : "Names"}, one per line</span>` +
      `<textarea name="others" rows="3" autocapitalize="off" spellcheck="false" placeholder="A customer&#10;A private project"></textarea></label></div>` +
      hintHTML("lock", "The list stays on this computer."),
    buttons: submitHTML("Save the names")},
  {send: async picked => {
    const words = picked.getAll("word"), typed = picked.get("others").split("\n").filter(line => line.trim());
    const declined = options.map(({value}) => value).filter(word => !words.includes(word));
    onDone(await post("/api/setup/private-words", {words, declined, typed}), words.length + typed.length ? "Saved the private names"
      : known.words.length ? "Emptied the list of private names" : "Left out the suggested names");
  }});
}

function drawDesktop(element, {setup, onDone, isOpen}) {
  const text = "kulmine gets its own window and its place in the Dock. This computer builds the app and puts it in Applications.";
  const isInstalled = ({parts}) => parts.find(({key}) => key === "desktop").status === "ready";
  if (isInstalled(setup)) {
    return drawStep(element, {title: "The desktop app is installed", text: "Open kulmine from Applications. The app updates itself.", buttons: submitHTML("Back to Settings")},
      {send: () => onDone(setup, "")});
  }
  const form = drawStep(element, {title: "Install the desktop app", text, body: hintHTML("later", "The first build takes about a minute."), buttons: submitHTML("Install the app")},
    {send: async () => {
      let state = await post("/api/setup/desktop", {});
      const button = form.querySelector("[type=submit]");
      button.disabled = true;
      button.innerHTML = `${iconHTML("later")}Building the app…`;
      try {
        while (state.desktop_install.is_running && isOpen()) {
          await new Promise(resolve => { setTimeout(resolve, DESKTOP_POLL_MS); });
          state = await read("/api/setup");
        }
      } finally {
        button.disabled = false;
        button.textContent = "Install the app";
      }
      if (state.desktop_install.error) throw new Error(state.desktop_install.error);
      if (isOpen()) onDone(state, "Installed kulmine in Applications");
    }});
  // A build another window started goes on here.
  if (setup.desktop_install.is_running) form.requestSubmit();
}

const DRAW_BY_NAME = {linear: drawLinear, linear_sign_in: drawLinearSignIn, languages: drawLanguages, private_words: drawPrivateWords, desktop: drawDesktop};

/** The name of the form at an address of the Settings screen, or an empty string for the list. */
export const formIn = hash => Object.hasOwn(DRAW_BY_NAME, hash.slice(1)) ? hash.slice(1) : "";

/** Draws a form. `setup` is the state of the parts, `onDone(setup, label)` takes the state after the change and the name of the
 * change, and `isOpen()` says whether the user is still on the form. */
export const drawForm = (element, name, options) => DRAW_BY_NAME[name](element, options);
