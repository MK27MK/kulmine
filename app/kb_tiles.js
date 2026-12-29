// The tiles of the knowledge base (KB) screen: several files open side by side, which the user drags, resizes and closes. Dragon, a
// tiling engine for React (`vendor/dragon.js`, built by `vendor/build_dragon.sh`), lays them out and answers the gestures; React
// draws the frame of a tile alone, and the screen draws the file in the tile's own element.
import {toolHTML} from "/actions.js";
import {DragonReact, NO_HOST, animateLayout, createElement, createRoot, startTileDrag} from "/vendor/dragon.js";

const GAP_PX = 8;
const COMPONENT = "File";

/** The tiles inside `host`. The screen gives each tile its content with `fill(tile)`, where `tile` is `{id, element}`, and hears
 * when another tile becomes the active one (`onActivate`), when one leaves (`onClose`) and when the layout changes (`onChange`). */
export class Tiles {
  constructor(host, {fill, onActivate, onClose, onChange}) {
    Object.assign(this, {fill, onActivate, onClose, onChange, tileById: new Map(), api: null});
    const Content = ({api: {id}}) => createElement("div", {className: "tile-content", ref: box => this.tileById.get(id)?.attach(box)});
    const Bar = ({api: panel, containerApi}) => createElement("div", {className: "tile-bar", dangerouslySetInnerHTML: {__html: toolHTML("close", {act: "close-tile", name: "Close the tile", key: ""})},
      onPointerDown: ({target, nativeEvent}) => { if (!target.closest("button")) startTileDrag(containerApi, panel, nativeEvent); }});
    this.ready = new Promise(resolve => {
      createRoot(host).render(createElement(DragonReact, {
        components: {[COMPONENT]: Content}, defaultTabComponent: Bar, theme: {gap: GAP_PX},
        // A drop or a resize reaches the saved layout once Dragon has written it.
        host: {...NO_HOST, recordStep: () => queueMicrotask(() => this.onChange())},
        onReady: ({api}) => {
          this.api = api;
          api.onDidActivePanelChange(panel => {
            this.fit();
            if (panel) this.onActivate(this.tileById.get(panel.id));
          });
          api.onDidLayoutChange(() => this.onChange());
          resolve();
        },
      }));
    });
    // A narrow window has room for one tile: the active one covers the others.
    new MutationObserver(() => this.fit()).observe(document.body, {attributes: true, attributeFilter: ["class"]});
  }

  get all() { return [...this.tileById.values()]; }

  get active() { return this.tileById.get(this.api?.activePanel?.id); }

  fit() {
    if (!this.api) return;
    const isNarrow = document.body.classList.contains("narrow");
    this.api.maximize(isNarrow && this.tileById.size > 1 ? this.api.activePanel?.id ?? null : null);
  }

  /** A tile whose element enters the page when React draws its frame, which `attached` waits for. */
  newTile(id) {
    const element = document.createElement("div"), tile = {id, element};
    element.className = "pane";
    tile.attached = new Promise(resolve => {
      tile.attach = box => {
        if (!box) return;
        // To append it again would reload the pages inside it.
        if (element.parentNode !== box) box.append(element);
        resolve();
      };
    });
    this.tileById.set(id, tile);
    this.fill(tile);
    return tile;
  }

  /** Opens a tile on the side `direction` ("left", "right", "above" or "below") of the tile `reference`, and makes it active. */
  add({reference = this.active, direction = "right"} = {}) {
    let number = 1;
    while (this.tileById.has(`tile-${number}`)) number++;
    const tile = this.newTile(`tile-${number}`);
    this.api.exitMaximizedGroup();
    animateLayout(this.api, () => this.api.addPanel({id: tile.id, component: COMPONENT, ...(reference && {position: {referencePanel: reference.id, direction}})}));
    this.fit();
    return tile;
  }

  activate(tile) { this.api.setActivePanel(tile.id); }

  /** Closes a tile. The last one stays. */
  close(tile) {
    if (this.tileById.size < 2) return;
    this.tileById.delete(tile.id);
    this.onClose(tile);
    animateLayout(this.api, () => this.api.removePanel(tile));
    this.fit();
  }

  /** The tile that holds an element of the page. */
  tileOf(target) { return this.tileById.get(target?.closest?.("[data-dragon-tile]")?.dataset.dragonTile); }

  /** The layout to save, for `restore`. */
  layout() { return this.api.toJSON(); }

  /** Opens the tiles of a saved layout. Returns whether it could be read. */
  restore(layout) {
    const ids = Object.keys(layout?.panels ?? {});
    if (!ids.length) return false;
    for (const id of ids) this.newTile(id);
    try { this.api.fromJSON(layout); } catch { this.api.clear(); }
    const openIds = new Set(this.api.panels.map(({id}) => id));
    for (const id of ids) if (!openIds.has(id)) this.tileById.delete(id);
    return openIds.size > 0;
  }
}

/** The side of a tile nearest to a point of the window. */
export function nearestSide(tile, {clientX, clientY}) {
  const {left, top, width, height} = tile.element.getBoundingClientRect(), across = (clientX - left) / width, down = (clientY - top) / height;
  const distanceBySide = {left: across, right: 1 - across, above: down, below: 1 - down};
  return Object.keys(distanceBySide).reduce((nearest, side) => distanceBySide[side] < distanceBySide[nearest] ? side : nearest);
}
