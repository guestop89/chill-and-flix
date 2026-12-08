(() => {
  const ui = (id) => document.getElementById(id);
  const player = ui("video");
  const welcome = ui("welcome");
  const avatars = {
    moon: { title: "Lune Chill & Flix", url: "/logo.svg" },
    general: { title: "The General", url: "/avatars/general.webp" },
    momotaro: { title: "Momotarō", url: "/avatars/momotaro.webp" },
    bunny: { title: "Big Buck Bunny", url: "/avatars/bunny.webp" },
  };
  let activeProfile;
  let profiles = [];
  let chosenAvatar = "moon";
  let introTimers = [];
  let period = "week";
  let requestNo = 0;

  async function api(path, data) {
    const response = await fetch(path, data === undefined ? {cache:"no-store"} : {
      method:"POST", headers:{"Content-Type":"application/json","X-ChillFlix-Profile":"1"}, body:JSON.stringify(data),
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || "Le serveur ne répond pas.");
    }
    return response.json();
  }

  function imageFor(key) {
    const img = document.createElement("img");
    img.src = (avatars[key] || avatars.moon).url;
    img.alt = "";
    return img;
  }

  function select(profile) {
    flush();
    activeProfile = profile;
    ui("switch-profile").textContent = profile.name;
    ui("switch-profile").title = "Changer de profil · " + profile.name;
    welcome.close();
    if (!ui("stats-panel").hidden) refreshStats();
    ui("switch-profile").focus();
  }

  function drawProfiles() {
    const grid = ui("profile-list");
    grid.replaceChildren();
    for (const profile of profiles) {
      const card = document.createElement("button");
      card.className = "profile-card";
      const name = document.createElement("strong");
      name.textContent = profile.name;
      const genre = document.createElement("small");
      genre.textContent = profile.genre;
      card.append(imageFor(profile.avatar), name, genre);
      card.onclick = () => select(profile);
      grid.append(card);
    }
    const add = document.createElement("button");
    add.className = "profile-card add-profile";
    const icon = document.createElement("span");
    icon.textContent = "+";
    icon.setAttribute("aria-hidden", "true");
    const text = document.createElement("strong");
    text.textContent = "Ajouter un profil";
    add.append(icon, text);
    add.onclick = editor;
    grid.append(add);
    grid.querySelector("button")?.focus();
  }

  async function picker() {
    for (const timer of introTimers) clearTimeout(timer);
    introTimers = [];
    ui("intro").hidden = true;
    ui("profile-editor").hidden = true;
    ui("profile-picker").hidden = false;
    ui("profile-cancel").hidden = !activeProfile;
    ui("profile-retry").hidden = true;
    ui("profile-status").textContent = "Chargement des profils…";
    ui("profile-list").replaceChildren();
    try {
      profiles = await api("/api/profiles");
      ui("profile-status").textContent = "";
      drawProfiles();
    } catch (error) {
      ui("profile-status").textContent = error.message;
      ui("profile-retry").hidden = false;
    }
  }

  function editor() {
    ui("profile-picker").hidden = true;
    ui("profile-editor").hidden = false;
    ui("profile-form").reset();
    ui("profile-create-status").textContent = "";
    chosenAvatar = "moon";
    for (const button of ui("avatar-list").children) button.setAttribute("aria-pressed", String(button.dataset.avatar === chosenAvatar));
    ui("profile-name").focus();
  }

  for (const [key, detail] of Object.entries(avatars)) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.avatar = key;
    button.className = "avatar-choice";
    const name = document.createElement("span");
    name.textContent = detail.title;
    button.append(imageFor(key), name);
    button.onclick = () => {
      chosenAvatar = key;
      for (const option of ui("avatar-list").children) option.setAttribute("aria-pressed", String(option === button));
    };
    ui("avatar-list").append(button);
  }

  ui("profile-form").onsubmit = async (event) => {
    event.preventDefault();
    const save = ui("profile-save");
    save.disabled = true;
    ui("profile-back").disabled = true;
    ui("profile-create-status").textContent = "Création du profil…";
    try {
      const profile = await api("/api/profiles", {name:ui("profile-name").value, genre:ui("profile-genre").value, avatar:chosenAvatar});
      select(profile);
    } catch (error) {
      ui("profile-create-status").textContent = error.message;
    } finally {
      save.disabled = false;
      ui("profile-back").disabled = false;
    }
  };

  ui("profile-back").onclick = picker;
  ui("profile-retry").onclick = picker;
  ui("profile-cancel").onclick = () => welcome.close();
  ui("skip-intro").onclick = picker;
  ui("switch-profile").onclick = () => {
    player.pause();
    flush();
    welcome.showModal();
    picker();
  };
  welcome.addEventListener("cancel", (event) => {
    if (!activeProfile || ui("profile-save").disabled) event.preventDefault();
  });

  function duration(milliseconds) {
    const seconds = Math.round(milliseconds / 1000);
    if (seconds < 60) return seconds + " s";
    const minutes = Math.floor(seconds / 60);
    return minutes < 60 ? minutes + " min" : Math.floor(minutes / 60) + " h " + String(minutes % 60).padStart(2, "0") + " min";
  }

  function periodLabel(start, currentPeriod) {
    const options = currentPeriod === "year" ? {month:"short", year:"2-digit"} : {day:"numeric", month:"short"};
    return new Intl.DateTimeFormat("fr-FR", {...options, timeZone:"UTC"}).format(new Date(start + "T12:00:00Z"));
  }

  function svgNode(tag, attrs, content) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (content) node.textContent = content;
    return node;
  }

  function drawStats(result, currentPeriod) {
    ui("stat-duration").textContent = duration(result.milliseconds);
    ui("stat-videos").textContent = result.videos;
    ui("stat-days").textContent = result.active_days;
    ui("stats-status").textContent = result.milliseconds ? "" : "Lance une vidéo pour voir tes premières stats ici.";
    const points = result.points;
    const ceiling = Math.max(1000, ...points.map(point => point.milliseconds));
    const box = {left:101, right:736, top:24, bottom:186};
    const coords = points.map((point, index) => [
      box.left + index * (box.right - box.left) / Math.max(1, points.length - 1),
      box.bottom - (box.bottom - box.top) * point.milliseconds / ceiling,
    ]);
    const graph = svgNode("svg", {viewBox:"0 0 760 224", role:"img", "aria-label":"Courbe du temps de visionnage", class:"watch-graph"});
    [0,.5,1].forEach((fraction) => {
      const y = box.bottom - fraction * (box.bottom - box.top);
      graph.append(svgNode("line", {x1:box.left,x2:box.right,y1:y,y2:y,class:"graph-grid"}),
        svgNode("text", {x:box.left-12,y:y+4,"text-anchor":"end"}, duration(ceiling * fraction)));
    });
    const trace = coords.map(([x,y]) => x + "," + y);
    graph.append(svgNode("polygon", {class:"graph-fill",points:[box.left+","+box.bottom,...trace,box.right+","+box.bottom].join(" ")}),
      svgNode("polyline",{class:"graph-line",points:trace.join(" ")}));
    const labels = new Set([0, Math.round((points.length-1)/2), points.length-1]);
    for (const [index, [x,y]] of coords.entries()) {
      if (points.length <= 12 || points[index].milliseconds) {
        const dot = svgNode("circle",{cx:x,cy:y,r:3,class:"graph-dot"});
        dot.append(svgNode("title",{},periodLabel(points[index].start,currentPeriod) + " : " + duration(points[index].milliseconds)));
        graph.append(dot);
      }
      if (labels.has(index)) graph.append(svgNode("text",{x,y:215,"text-anchor":index===0?"start":index===points.length-1?"end":"middle"}, periodLabel(points[index].start,currentPeriod)));
    }
    ui("chart").replaceChildren(graph);
    const rows = points.map(point => {
      const row = document.createElement("tr");
      for (const value of [periodLabel(point.start,currentPeriod),duration(point.milliseconds)]) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    });
    ui("stats-rows").replaceChildren(...rows);
    ui("stats-table").hidden = false;
  }

  async function refreshStats() {
    if (!activeProfile) return;
    const now = ++requestNo;
    const currentPeriod = period;
    ui("stats-profile").textContent = activeProfile.name + " · " + ({week:"7 derniers jours",month:"30 derniers jours",year:"12 derniers mois"})[period];
    ui("stats-status").textContent = "Chargement…";
    for (const id of ["stat-duration","stat-videos","stat-days"]) ui(id).textContent = "–";
    ui("chart").replaceChildren();
    ui("stats-table").hidden = true;
    try {
      await flush();
      const result = await api("/api/stats?" + new URLSearchParams({profile:activeProfile.id, period:currentPeriod}));
      if (now === requestNo) drawStats(result, currentPeriod);
    } catch (error) {
      if (now === requestNo) ui("stats-status").textContent = error.message;
    }
  }

  const periods = document.querySelectorAll("[data-period]");
  for (const button of periods) button.onclick = () => {
    period = button.dataset.period;
    for (const option of periods) option.setAttribute("aria-pressed", String(option === button));
    refreshStats();
  };
  document.addEventListener("chillflix:section", event => { if (event.detail === "stats") refreshStats(); });

  let currentVideo, lastSample;
  let milliseconds = 0;
  let inFlight = Promise.resolve();
  const waiting = new Map();

  function randomEvent() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2,"0")).join("");
  }

  function enqueue() {
    if (!activeProfile || !currentVideo || milliseconds < 1) return;
    const event = randomEvent();
    waiting.set(event, {event, profile:activeProfile.id, video:currentVideo, milliseconds:Math.round(Math.min(milliseconds,20000))});
    milliseconds = 0;
  }

  function flush() {
    enqueue();
    inFlight = inFlight.then(async () => {
      for (const [event, data] of waiting) {
        try {
          const response = await fetch("/api/watch", {method:"POST",keepalive:true,
            headers:{"Content-Type":"application/json","X-ChillFlix-Profile":"1"},body:JSON.stringify(data)});
          if (response.ok || response.status === 400) waiting.delete(event);
        } catch { break; }
      }
    });
    return inFlight;
  }

  player.addEventListener("chillflix:video", (event) => {
    flush();
    currentVideo = event.detail;
    lastSample = undefined;
    milliseconds = 0;
  });
  player.addEventListener("timeupdate", () => {
    if (!activeProfile || !currentVideo || player.paused || player.seeking || player.ended) {
      lastSample = undefined;
      return;
    }
    const sample = {wall:performance.now(), position:player.currentTime};
    if (lastSample) {
      const wall = sample.wall - lastSample.wall;
      const moved = 1000 * (sample.position - lastSample.position) / Math.max(.25,player.playbackRate);
      if (wall > 0 && wall < 4000 && moved > 0 && moved < wall + 750) milliseconds += Math.min(wall,moved);
      if (milliseconds >= 7500) flush();
    }
    lastSample = sample;
  });
  for (const event of ["seeking","waiting","ratechange"]) player.addEventListener(event, () => { lastSample = undefined; });
  for (const event of ["pause","ended"]) player.addEventListener(event, () => { lastSample = undefined; flush(); });
  window.addEventListener("pagehide", () => {
    enqueue();
    for (const data of waiting.values()) fetch("/api/watch", {method:"POST",keepalive:true,
      headers:{"Content-Type":"application/json","X-ChillFlix-Profile":"1"},body:JSON.stringify(data)}).catch(()=>{});
  });

  welcome.showModal();
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || document.body.classList.contains("still")) picker();
  else {
    introTimers.push(setTimeout(() => {
      const line = ui("intro-line");
      line.textContent = "…sur Chill n Flix !";
      line.classList.add("intro-slide");
    }, 750));
    introTimers.push(setTimeout(picker, 1900));
  }
})();
