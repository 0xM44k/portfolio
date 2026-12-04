// Runs before first paint so the layout is decided once and does not jump.
(function () {
  var root = document.documentElement;
  root.classList.add("js");
  var saved = null;
  try { saved = localStorage.getItem("maak-3d"); } catch (e) { /* storage blocked */ }
  var calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (saved === "off" || (calm && saved !== "on")) return;
  function usable(options) {
    var gl = document.createElement("canvas").getContext("webgl2", options);
    var lose = gl && gl.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
    return !!gl;
  }
  try {
    // A browser drawing 3D without a graphics card refuses the first request. Such a
    // visitor gets the still pictures, and can switch 3D on with the button.
    if (usable({ failIfMajorPerformanceCaveat: true }) || (saved === "on" && usable())) root.classList.add("has-3d");
    else if (!usable()) root.classList.add("no-webgl");
  } catch (e) { root.classList.add("no-webgl"); }
})();
