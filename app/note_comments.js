// The tint of the commented passages in the editor of a note. The editor draws a table, a block of code or a formula in place of its
// lines: a comment on some of them tints the whole block.
import {Decoration, EditorView, StateEffect, StateField, livePreview} from "/note_editor.js";
import {placeOf} from "/note_passages.js";

/** Shows on an editor the comments on its note, each with the words of its passage. */
export const showComments = StateEffect.define();

const TINT = Decoration.mark({class: "k-commented"});
const commentsWithPlace = (comments, source) => comments.map(comment => ({comment, place: placeOf(source, comment)})).filter(({place}) => place);

/** `comments` are the ones shown, and `passages` those whose words the note still holds, each with its place. */
const commentedText = StateField.define({
  create: () => ({comments: [], passages: []}),
  update(shown, {effects, docChanged, newDoc}) {
    const comments = effects.findLast(effect => effect.is(showComments))?.value ?? shown.comments;
    return docChanged || comments !== shown.comments ? {comments, passages: commentsWithPlace(comments, newDoc.toString())} : shown;
  },
  provide: field => EditorView.decorations.from(field, ({passages}) => Decoration.set(passages.map(({place: {from, to}}) => TINT.range(from, to)), true)),
});

const tintBlocks = EditorView.updateListener.of(({view}) => {
  const {passages} = view.state.field(commentedText);
  for (const block of view.contentDOM.querySelectorAll(":scope > :not(.cm-line)")) {
    const position = view.posAtDOM(block);
    let isCommented = false;
    view.state.field(livePreview).between(position, position, (from, to, {spec}) => {
      if (spec.block && from === position) isCommented = passages.some(({place}) => place.from < to && from < place.to);
    });
    block.classList.toggle("k-commented-block", isCommented);
  }
});

export const commentTint = [commentedText, tintBlocks];

/** The comment whose passage covers a position of the note, the shortest passage first. */
export const commentAt = ({state}, position) => state.field(commentedText).passages.filter(({place: {from, to}}) => from <= position && position <= to)
  .sort(({place: firstPlace}, {place: secondPlace}) => (firstPlace.to - firstPlace.from) - (secondPlace.to - secondPlace.from))[0]?.comment;
