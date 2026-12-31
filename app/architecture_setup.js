// The view "Setup" of the Architecture screen: the next step, the parts of kulmine to set up in the project and on this computer, and
// the forms that set them up, each at an address of its own, such as `#setup/linear`.
import {watchFailure} from "/changes.js";
import {keepFocus} from "/kb_tree.js";
import {drawForm} from "/setup_forms.js";
import {setupHTML} from "/setup_list.js";
import {post, read, toast} from "/shared.js";
import {failureHTML} from "/tree.js";

const $ = selector => document.querySelector(selector);
const LOADING = '<p class="empty" role="status">Loading…</p>';
export const SETUP_ADDRESS = "#setup";

export class SetupView {
  /** `changes` keeps the user's changes for Undo (`changes.js`), `visit(address)` leads to another view, and `isShown()` tells whether
   * the view is on the screen. */
  constructor({changes, visit, isShown}) {
    Object.assign(this, {changes, visit, isShown, setup: null, shownForm: "", drawnMarkup: "", hasFailed: false});
    $("#setup-list").innerHTML = LOADING;
    $("#setup-back").addEventListener("click", () => visit(SETUP_ADDRESS));
    $("#setup-list").addEventListener("click", event => this.pick(event));
    watchFailure({hasFailed: () => this.hasFailed && isShown(), retry: () => this.read()});
  }

  async read() {
    try {
      this.take(await read("/api/setup"));
      this.hasFailed = false;
    } catch (error) {
      this.hasFailed = true;
      this.drawnMarkup = "";
      $("#setup-list").innerHTML = failureHTML(error);
      if (this.isShown()) $("#setup-list button").focus({preventScroll: true});
      return;
    }
    // The form in the address waits for the state of its part.
    if (this.isShown() && this.shownForm && !$("#setup-form form")) this.drawForm();
  }

  /** Takes the state of the parts, draws their list and counts the steps left on the view's button. */
  take(setup) {
    this.setup = setup;
    $("#n-steps").textContent = setup.next?.n_of_steps_left ?? "";
    const markup = setupHTML(setup);
    if (markup !== this.drawnMarkup) keepFocus($("#setup-list"), () => { $("#setup-list").innerHTML = this.drawnMarkup = markup; });
  }

  /** Shows the list, or the form with this name in its place. */
  show(formName) {
    const wasForm = this.shownForm;
    if (!this.setup) this.read();
    $("#setup-form").hidden = !formName;
    $("#setup-list").hidden = Boolean(formName);
    if (formName === wasForm) return;
    this.shownForm = formName;
    $("#setup-form-content").innerHTML = formName && !this.setup ? LOADING : "";
    if (formName && this.setup) this.drawForm();
  }

  drawForm() {
    const formName = this.shownForm;
    scrollTo(0, 0);
    drawForm($("#setup-form-content"), formName, {setup: this.setup, isOpen: () => this.isShown() && this.shownForm === formName, onDone: (setup, label) => {
      this.visit(SETUP_ADDRESS);
      this.take(setup);
      if (setup.change) this.keep(setup, label);
      else if (label) toast(label);
    }});
  }

  /** Keeps in the history a change the app has made. `change` is the id for its undo, and each answer brings the id for the step
   * back. */
  keep({change}, label) {
    let changeId = change;
    const restore = async () => {
      const setup = await post("/api/setup/restore", {change: changeId});
      changeId = setup.change;
      this.take(setup);
    };
    this.changes.keep({label, run: restore, takeBack: restore, path: "", key: ""});
  }

  pick({target}) {
    const skipButton = target.closest("[data-skip]"), requestLink = target.closest("[data-request]");
    if (skipButton) this.skip(skipButton.dataset.skip);
    else if (requestLink) toast(`Press Enter in Claude Code to send \`${requestLink.dataset.request}\``);
    else if (target.closest(".empty button")) this.read();
  }

  skip(key) {
    return this.changes.runNext(async () => {
      const {name, owner} = [this.setup.next, this.setup.suggestion].find(proposal => proposal?.key === key);
      const setup = await post("/api/setup/skip", {name: key, is_skipped: true});
      this.take(setup);
      this.keep(setup, `Skipped ${name}${owner === "project" ? " for everyone on the project" : ""}`);
    });
  }
}
