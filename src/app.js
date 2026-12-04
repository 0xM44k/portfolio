// Page behaviour. The 3D scene is a separate bundle, fetched only when it will be shown.
const root = document.documentElement;

filters();
stage(document.querySelector(".stage"));

// Show the tools of one area. Without scripting every tool is listed and these buttons stay hidden.
function filters() {
  const bar = document.querySelector(".filters");
  if (!bar) return;
  const cards = [...document.querySelectorAll(".card")];
  const count = document.querySelector(".count");
  bar.hidden = false;
  bar.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter]");
    if (!button) return;
    for (const b of bar.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b === button));
    let shown = 0;
    for (const card of cards) {
      card.hidden = !!button.dataset.filter && card.dataset.group !== button.dataset.filter;
      if (!card.hidden) shown++;
    }
    count.textContent = button.dataset.filter ? `Showing ${shown} of ${cards.length} tools` : "";
  });
}

function stage(slot) {
  if (!slot) return;
  const canvas = slot.querySelector("canvas");
  const screen = slot.querySelector(".screen");
  const pauseButton = slot.querySelector(".pause");
  const viewButton = slot.querySelector(".view-3d");
  const home = slot.dataset.mode === "home";

  let scene = null;
  let loading = false;
  let paused = false;
  let slowedOnce = false;
  let visible = true;

  const store = (key, value) => { try { localStorage.setItem(key, value); } catch { /* storage blocked */ } };

  function labelButtons() {
    const on = root.classList.contains("has-3d");
    viewButton.hidden = root.classList.contains("no-webgl");
    viewButton.textContent = on ? "3D off" : "3D on";
    pauseButton.hidden = !on;
    pauseButton.setAttribute("aria-pressed", String(paused));
    pauseButton.textContent = paused ? "Motion paused" : "Pause motion";
  }

  function drop() {
    scene?.destroy();
    scene = null;
    root.classList.remove("scene-ready");
    screen.classList.remove("pickable");
  }

  function fallBack() {
    drop();
    root.classList.remove("has-3d");
    root.classList.add("no-webgl");
    labelButtons();
  }

  // On a device that cannot keep up, stop the idle motion once. The button turns it back on.
  function slowDown() {
    if (slowedOnce || paused) return;
    slowedOnce = paused = true;
    scene?.setPaused(true);
    labelButtons();
  }

  async function start() {
    if (scene || loading) return;
    loading = true;
    try {
      const { createScene } = await import("./scene.js");
      const data = JSON.parse(document.getElementById("evidence").textContent);
      const made = await createScene(canvas, data, { tool: slot.dataset.tool, onLost: fallBack, onSlow: slowDown });
      if (!root.classList.contains("has-3d")) { made.destroy(); return; }
      scene = made;
      scene.setPaused(paused);
      scene.setVisible(visible);
      root.classList.add("scene-ready");
    } catch (error) {
      console.warn("3D view unavailable:", error.message);
      fallBack();
    } finally {
      loading = false;
    }
  }

  viewButton.addEventListener("click", () => {
    const turnOn = !root.classList.contains("has-3d");
    store("maak-3d", turnOn ? "on" : "off");
    root.classList.toggle("has-3d", turnOn);
    if (!turnOn) drop();
    labelButtons();
    if (turnOn) start();
  });

  pauseButton.addEventListener("click", () => {
    paused = !paused;
    scene?.setPaused(paused);
    labelButtons();
  });

  // Pointer position within the drawing, from -1 to 1 on each axis.
  const within = (event) => {
    const box = canvas.getBoundingClientRect();
    return [(event.clientX - box.left) / box.width * 2 - 1, (event.clientY - box.top) / box.height * 2 - 1];
  };
  addEventListener("pointermove", (e) => scene?.setPointer(e.clientX / innerWidth * 2 - 1, e.clientY / innerHeight * 2 - 1), { passive: true });

  // On the home page each compartment of the opened block leads to its tool. The cards below do the same
  // for keyboard and screen reader users.
  if (home) {
    canvas.addEventListener("pointermove", (e) => screen.classList.toggle("pickable", !!scene?.hover(...within(e))), { passive: true });
    canvas.addEventListener("pointerleave", () => { scene?.hover(null); screen.classList.remove("pickable"); });
    canvas.addEventListener("click", (e) => {
      const name = scene?.hover(...within(e));
      if (name) location.assign(`tools/${name}.html`);
    });
  }

  // Draw nothing while the picture is scrolled out of view.
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    scene?.setVisible(visible);
  }).observe(screen);

  // Coming back with the Back button can restore the page without running it again.
  addEventListener("pageshow", (e) => { if (e.persisted) { screen.classList.remove("pickable"); scene?.hover(null); scene?.resize(); } });

  labelButtons();
  if (root.classList.contains("has-3d")) start();
}
