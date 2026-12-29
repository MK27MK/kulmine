// The store of a page or a screen of the web app: the collections of page_data.py, read again every few seconds while the
// page shows, so the agent's answers appear without a reload.
import {post} from "/shared.js";

const POLL_MS = 4000;

/** The store at `path`, the address the web app knows it by. It reads nothing until `start`. `route` is the part of the web app that
 * keeps the store. */
export function createStore(path, route = "/api/page-data") {
  const listeners = [];
  let lastCollectionsJson = "";
  let lastSave = Promise.resolve();
  let n_of_saves = 0;
  let n_of_saves_under_way = 0;
  let tellReady;

  const store = {
    path,
    // The address of the page's file on this computer.
    file: "",
    collections: {},
    ready: new Promise(resolve => { tellReady = resolve; }),
    onChange: listener => listeners.push(listener),
    /** Applies one operation to a document of the page, after the writes before it. */
    save(collection, operation, id, content) {
      n_of_saves += 1;
      n_of_saves_under_way += 1;
      const saved = lastSave.then(() => post(route, {page: path, collection, operation, id, doc: content}))
        .finally(() => { n_of_saves_under_way -= 1; }).then(answer => receive(answer.collections));
      lastSave = saved.catch(() => {});
      return saved;
    },
    /** Reads the store now, and again while the page shows. */
    start() {
      const pollWhenVisible = () => { if (document.visibilityState === "visible") poll(); };
      poll();
      setInterval(pollWhenVisible, POLL_MS);
      document.addEventListener("visibilitychange", pollWhenVisible);
    },
  };

  function receive(collections) {
    const collectionsJson = JSON.stringify(collections);
    if (collectionsJson === lastCollectionsJson) return;
    lastCollectionsJson = collectionsJson;
    store.collections = collections;
    listeners.forEach(listener => listener(collections));
  }

  async function poll() {
    if (n_of_saves_under_way) return;
    const n_of_saves_before = n_of_saves;
    const response = await fetch(`${route}?page=${encodeURIComponent(path)}`, {cache: "no-store"}).catch(() => null);
    if (!response?.ok) return;
    const {collections, file} = await response.json();
    store.file = file;
    // A write that went out meanwhile makes this answer an old one.
    if (n_of_saves === n_of_saves_before) receive(collections);
    tellReady();
  }

  return store;
}
