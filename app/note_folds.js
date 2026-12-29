// Folds the unchanged lines of a note compared side by side, `23 unchanged lines`, and keeps each block widget (a table, a
// picture, an HTML block) whole: the merge library folds by lines alone, and hides a widget that a fold cuts in two.
import {Decoration, EditorView, Prec, StateEffect, StateField, WidgetType, livePreview} from "/note_editor.js";

const N_OF_LINES_AROUND = 2, FEWEST_FOLDED_LINES = 6;
const unfold = StateEffect.define();

class FoldWidget extends WidgetType {
  constructor(index, n_of_lines, onUnfold) {
    super();
    Object.assign(this, {index, n_of_lines, onUnfold});
  }

  eq({index, n_of_lines}) {
    return this.index === index && this.n_of_lines === n_of_lines;
  }

  toDOM() {
    const button = document.createElement("div");
    Object.assign(button, {className: "cm-collapsedLines", role: "button", tabIndex: 0, textContent: `${this.n_of_lines} unchanged lines`});
    button.addEventListener("click", () => this.onUnfold(this.index));
    return button;
  }

  ignoreEvent(event) {
    return event instanceof MouseEvent;
  }

  get estimatedHeight() {
    return 56;
  }
}

/** The numbers of the lines a block widget covers below its first line. */
function lineNumbersInsideWidgets(state) {
  const lineNumbers = new Set();
  state.field(livePreview).between(0, state.doc.length, (from, to, {spec}) => {
    if (!spec.widget && !spec.block) return;
    const lastNumber = state.doc.lineAt(to).number;
    for (let number = state.doc.lineAt(from).number + 1; number <= lastNumber; number++) lineNumbers.add(number);
  });
  return lineNumbers;
}

/** Folds the long stretches of unchanged lines of `merge`, a MergeView, in both its editors. Returns the function that unfolds the ones
 * around a position of one of the editors. */
export function foldUnchanged(merge) {
  const {chunks} = merge, views = [merge.a, merge.b], insideNumbers = views.map(({state}) => lineNumbersInsideWidgets(state)), foldsByView = views.map(() => []), foldFields = [];
  const onUnfold = index => { for (const view of views) view.dispatch({effects: unfold.of(index)}); };
  for (let index = 0; index <= chunks.length; index++) {
    const previous = chunks[index - 1], next = chunks[index];
    const firstNumbers = views.map(({state: {doc}}, side) => previous ? doc.lineAt(Math.min(doc.length, side ? previous.toB : previous.toA)).number : 1);
    const {doc} = merge.a.state, endNumber = next ? doc.lineAt(Math.min(doc.length, next.fromA)).number : doc.lines + 1;
    const isInsideWidget = offset => firstNumbers.some((number, side) => insideNumbers[side].has(number + offset));
    let start = previous ? N_OF_LINES_AROUND : 0, end = endNumber - firstNumbers[0] - (next ? N_OF_LINES_AROUND : 0);
    while (start < end && isInsideWidget(start)) start++;
    while (start < end && isInsideWidget(end)) end--;
    if (end - start < FEWEST_FOLDED_LINES) continue;
    for (const [side, {state}] of views.entries()) {
      const widget = new FoldWidget(index, end - start, onUnfold), first = state.doc.line(firstNumbers[side] + start), last = state.doc.line(firstNumbers[side] + end - 1);
      foldsByView[side].push(Decoration.replace({widget, block: true}).range(first.from, last.to));
    }
  }
  for (const [side, view] of views.entries()) {
    const folds = StateField.define({
      create: () => Decoration.set(foldsByView[side]),
      update: (decorations, {changes, effects}) => {
        const unfoldedIndexes = effects.filter(effect => effect.is(unfold)).map(({value: index}) => index);
        return decorations.map(changes).update({filter: (from, to, {spec}) => !unfoldedIndexes.includes(spec.widget.index)});
      },
      provide: field => EditorView.decorations.from(field),
    });
    // Of two blocks that begin at the same position the editor draws the one with the higher precedence, and a fold may begin
    // at the hidden name of the note, at a table or at an HTML block.
    view.dispatch({effects: StateEffect.appendConfig.of(Prec.highest(folds))});
    foldFields.push(folds);
  }
  return (view, position) => {
    const indexes = [];
    view.state.field(foldFields[views.indexOf(view)]).between(position, position, (from, to, {spec}) => { indexes.push(spec.widget.index); });
    indexes.forEach(onUnfold);
  };
}
