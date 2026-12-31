// The shell of the screens with a sidebar, Context and KB (knowledge base): its width, which the user drags and kulmine
// remembers, and the narrow window, which shows the list or the open file. It runs right after the sidebar's HTML, so that the
// first frame has the user's width.
{
  const NARROW_PX = 860;
  // The narrowest list has room for the tools of a title row and for the button of the projects.
  const SIDE_PX = {min: 320, start: 320, max: 640};
  const KEY_STEP_PX = 16;
  const WIDTH_KEY = "kulmine.side-width";
  const root = document.documentElement, side = document.querySelector("#side");

  const resizer = document.createElement("div");
  resizer.id = "resizer";
  for (const [name, text] of Object.entries({role: "separator", tabindex: "0", "aria-orientation": "vertical", "aria-label": "Width of the list",
    "aria-valuemin": SIDE_PX.min, "aria-valuemax": SIDE_PX.max,
    // As thin as in any split window, and lit along its whole height on focus.
    "data-ui-ignore": "hit focus"})) resizer.setAttribute(name, text);
  side.append(resizer);

  const setWidth = width => {
    const width_px = Math.round(Math.min(SIDE_PX.max, Math.max(SIDE_PX.min, width)));
    root.style.setProperty("--side-width", `${width_px}px`);
    resizer.setAttribute("aria-valuenow", width_px);
    return width_px;
  };
  const keepWidth = width => localStorage.setItem(WIDTH_KEY, setWidth(width));
  setWidth(Number(localStorage.getItem(WIDTH_KEY)) || SIDE_PX.start);

  resizer.addEventListener("pointerdown", event => {
    if (event.button) return;
    event.preventDefault();
    resizer.setPointerCapture(event.pointerId);
    // The edge stays under the user's pointer.
    const offset = side.offsetWidth - event.clientX;
    const drag = pointer => setWidth(pointer.clientX + offset);
    resizer.classList.add("is-dragged");
    document.body.classList.add("resizing");
    resizer.addEventListener("pointermove", drag);
    resizer.addEventListener("lostpointercapture", () => {
      resizer.removeEventListener("pointermove", drag);
      resizer.classList.remove("is-dragged");
      document.body.classList.remove("resizing");
      keepWidth(side.offsetWidth);
    }, {once: true});
  });
  resizer.addEventListener("dblclick", () => keepWidth(SIDE_PX.start));
  resizer.addEventListener("keydown", event => {
    const widthChange = {ArrowLeft: -KEY_STEP_PX, ArrowRight: KEY_STEP_PX}[event.key];
    if (!widthChange) return;
    event.preventDefault();
    keepWidth(side.offsetWidth + widthChange);
  });

  const keepLayout = () => {
    const {paddingLeft, paddingRight} = getComputedStyle(document.body);
    document.body.classList.toggle("narrow", document.body.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight) < NARROW_PX);
  };
  keepLayout();
  new ResizeObserver(keepLayout).observe(document.body);
  // Before the observer, so that the toast, the menus and the toolbars placed on the same event measure the new layout.
  addEventListener("resize", keepLayout);
}
