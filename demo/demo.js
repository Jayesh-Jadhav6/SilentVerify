// Collects behavioral events and asks the API for a human score.
// Form field values are never read or sent.
(() => {
  const start = performance.now();
  const now = () => Math.round(performance.now() - start);
  const MAX_MOVES = 2000;
  const collecting = new URLSearchParams(location.search).get("collect") === "1";
  if (collecting) document.getElementById("collect-banner").hidden = false;

  const events = { moves: [], clicks: [], scrolls: [] };

  document.addEventListener("mousemove", (e) => {
    events.moves.push({ x: e.clientX, y: e.clientY, t: now() });
    if (events.moves.length > MAX_MOVES) events.moves.shift();
  });
  document.addEventListener("click", (e) => {
    events.clicks.push({ x: e.clientX, y: e.clientY, t: now() });
  });
  document.addEventListener("scroll", () => {
    events.scrolls.push({ y: window.scrollY, t: now() });
  }, { passive: true });

  const $ = (id) => document.getElementById(id);
  setInterval(() => {
    $("count-moves").textContent = events.moves.length;
    $("count-clicks").textContent = events.clicks.length;
    $("count-scrolls").textContent = events.scrolls.length;
    $("count-time").textContent = `${(now() / 1000).toFixed(1)} s`;
  }, 250);

  $("signup").addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = e.submitter || e.target.querySelector("button");
    button.disabled = true;
    const payload = {
      events,
      meta: {
        ua: navigator.userAgent.slice(0, 512),
        lang: navigator.language,
        screen_w: screen.width,
        screen_h: screen.height,
      },
      page_ms: now(),
      collect: collecting,
    };
    try {
      const res = await fetch("/api/v1/assess", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      showResult(await res.json());
    } catch (err) {
      showError(err);
    } finally {
      button.disabled = false;
    }
  });

  function showResult({ score, label }) {
    $("result").hidden = false;
    $("result").dataset.label = label;
    $("score-value").textContent = score.toFixed(2);
    $("score-bar").style.width = `${Math.round(score * 100)}%`;
    $("verdict").textContent = label === "human" ? "Verified human" : "Looks like a bot";
  }

  function showError(err) {
    console.error(err);
    $("result").hidden = false;
    $("result").dataset.label = "error";
    $("score-value").textContent = "–";
    $("score-bar").style.width = "0";
    $("verdict").textContent = "Couldn't reach the scoring service. Try again in a moment.";
  }
})();
