// The tree of an open file under review: its sections, each with its elements (a paragraph, a list item, a row of a table) before
// the sections under it. An approval covers a node with all the nodes under it, so all their texts together give the state of the
// node. The keys move along the same tree.

/** The states of a node: all of its texts wait for the user, some do, or none does. */
export const WAITING = "waiting", PARTLY_APPROVED = "partly", APPROVED = "approved";

/** Whether the user has yet to approve a part, or an element of it, as it reads now. A heading over other sections alone has no text
 * of its own to approve. */
export const isToReview = ({status, hasOwnText = true}) => hasOwnText && status !== "approved";

/** A section, a term or, with an `element`, an element of a section. `order` is its position on the page, and `lastOrder` the one
 * of the last node under it. */
class ReviewNode {
  constructor({part, element = null, parent = null, order}) {
    Object.assign(this, {part, element, parent, order, lastOrder: order, children: [], n_of_texts: 0, n_of_waiting: 0});
    this.key = part.key;
    this.id = element?.id ?? "";
    parent?.children.push(this);
  }

  get state() { return !this.n_of_waiting ? APPROVED : this.n_of_waiting === this.n_of_texts ? WAITING : PARTLY_APPROVED; }

  /** Whether the node is a text of its own: a section with elements has its text in them. */
  get isText() { return Boolean(this.element) || !this.part.elements?.length && this.part.hasOwnText !== false; }

  get isWaitingText() { return this.isText && isToReview(this.element ?? this.part); }

  covers(node) { return node.order >= this.order && node.order <= this.lastOrder; }
}

export class ReviewTree {
  /** `parts` are the sections or the terms of the file, in the order of the page. */
  constructor(parts) {
    this.nodes = [];
    this.nodeByAddress = new Map();
    const sectionByKey = new Map();
    for (const part of parts) {
      const section = this.add({part, parent: sectionByKey.get(part.parent) ?? null}), ancestors = [section];
      sectionByKey.set(part.key, section);
      for (const element of part.elements ?? []) {
        ancestors.length = Math.min(element.depth + 1, ancestors.length);
        ancestors.push(this.add({part, element, parent: ancestors.at(-1)}));
      }
    }
    this.roots = this.nodes.filter(({parent}) => !parent);
    // From the last to the first, so that a node is complete before it counts for its parent.
    for (const node of [...this.nodes].reverse()) {
      node.n_of_texts += Number(node.isText);
      node.n_of_waiting += Number(node.isWaitingText);
      if (!node.parent) continue;
      node.parent.lastOrder = Math.max(node.parent.lastOrder, node.lastOrder);
      node.parent.n_of_texts += node.n_of_texts;
      node.parent.n_of_waiting += node.n_of_waiting;
    }
  }

  add(content) {
    const node = new ReviewNode({...content, order: this.nodes.length});
    this.nodes.push(node);
    this.nodeByAddress.set(`${node.key}\n${node.id}`, node);
    return node;
  }

  /** The node of a section, or of one of its elements, null once it is gone. */
  nodeAt(key, id = "") { return this.nodeByAddress.get(`${key}\n${id}`) ?? null; }

  coveredBy(node) { return this.nodes.slice(node.order, node.lastOrder + 1); }

  elementsOf(key) { return this.coveredBy(this.nodeAt(key)).filter(node => node.element && node.key === key); }

  /** The nodes to stop at from `current` on: the highest ones that wait whole, and inside the others the elements that wait.
   * A node around `current` is open: the stops inside it count too. */
  stopsAround(current, nodes = this.roots) {
    return nodes.flatMap(node => {
      if (node.state === APPROVED) return [];
      const isStop = node.state === WAITING || node.isWaitingText, isOpen = node !== current && Boolean(current) && node.covers(current);
      return [...(isStop ? [node] : []), ...(isStop && !isOpen ? [] : this.stopsAround(current, node.children))];
    });
  }

  /** The next stop after `current`, or the one before it for a negative `direction`, null without any. After the last stop comes
   * the first again, and after the only one left the first inside it. `isCurrentIncluded` lets the next stop be `current`. */
  nextStop(current, direction, isCurrentIncluded = false) {
    const stops = this.stopsAround(current), order = current?.order ?? -1;
    if (direction < 0) return stops.findLast(stop => stop.order < order) ?? null;
    const nextStop = stops.find(stop => stop.order > order || isCurrentIncluded && stop === current) ?? stops[0] ?? null;
    return nextStop && nextStop === current && !isCurrentIncluded ? this.stopsAround(null, nextStop.children)[0] ?? nextStop : nextStop;
  }

  /** The node an arrow key leads to from `node`: the first inside it, the one around it, or the one beside it. */
  neighbourOf(node, arrowKey) {
    if (arrowKey === "ArrowRight") return node.children[0] ?? null;
    if (arrowKey === "ArrowLeft") return node.parent;
    const siblings = node.parent?.children ?? this.roots;
    return siblings[siblings.indexOf(node) + (arrowKey === "ArrowDown" ? 1 : -1)] ?? null;
  }

  /** The texts that an approval of `nodes` covers, or that lose it, in the form the server takes: by the key of the section, its
   * text with the ids of the elements, or with null for all of them. An approval leaves out the texts already approved. */
  textsOf(nodes, isApproving) {
    const textByKey = {};
    for (const node of nodes) {
      for (const {key, id, part, element, isText} of this.coveredBy(node)) {
        // A section covered whole goes without its elements: its approval also takes the text around them.
        const isSectionWhole = !node.element, isTaken = isSectionWhole ? !element && part.hasOwnText !== false : isText;
        if (!isTaken || isApproving && !isToReview(element ?? part)) continue;
        textByKey[key] ??= {text: part.text, elements: []};
        if (!element) textByKey[key].elements = null;
        else if (textByKey[key].elements && !textByKey[key].elements.includes(id)) textByKey[key].elements.push(id);
      }
    }
    return textByKey;
  }
}
