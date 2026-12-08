const element = (id) => document.getElementById(id);
const video = element("video");
const panel = element("player-panel");
let videos = [];
const labels = { film: "Film", series: "Série", anime: "Animé" };
let section = "remote";
let catalogError = "";
let loading = false;
let updateInFlight = false;
let lastCatalog = "";
let diskNames = [];
let playButton;

function closePlayer(restoreFocus = false) {
  video.dispatchEvent(new CustomEvent("chillflix:video", { detail: null }));
  video.pause();
  video.removeAttribute("src");
  video.load();
  panel.hidden = true;
  element("playback-error").textContent = "";
  if (restoreFocus) (playButton?.isConnected ? playButton : document.querySelector(`[data-section="${section}"]`)).focus();
}

function play(item, button) {
  closePlayer();
  playButton = button;
  element("playing").textContent = item.title;
  panel.hidden = false;
  video.src = item.url;
  video.dispatchEvent(new CustomEvent("chillflix:video", { detail: item.id }));
  video.play().catch(() => {});
  panel.scrollIntoView({ block: "nearest" });
  video.focus();
}

video.addEventListener("error", () => {
  if (!panel.hidden) {
    element("playback-error").textContent =
      "Le fichier est indisponible ou incompatible avec ce navigateur. Vérifie le disque ou essaie un MP4 (H.264/AAC).";
  }
});
element("close-player").onclick = () => closePlayer(true);

function videoCard(item) {
  const card = document.createElement("li");
  const button = document.createElement("button");
  const poster = document.createElement("span");
  const icon = document.createElement("span");
  const copy = document.createElement("span");
  const title = document.createElement("strong");
  const metadata = document.createElement("small");
  poster.className = "poster";
  poster.setAttribute("aria-hidden", "true");
  icon.textContent = "▶";
  if (item.id) {
    const still = document.createElement("img");
    still.alt = "";
    still.loading = "lazy";
    still.decoding = "async";
    still.src = "/art/" + encodeURIComponent(item.id) + "/frame";
    still.onerror = () => still.remove();
    poster.append(still);
  }
  poster.append(icon);
  copy.className = "card-copy";
  title.textContent = item.title;
  metadata.textContent = [labels[item.category], item.collection, item.format, item.source].filter(Boolean).join(" · ");
  copy.append(title, metadata);
  button.append(poster, copy);
  button.onclick = () => openDetails(item, button);
  card.className = item.category || "";
  card.append(button);
  return card;
}

function render() {
  const query = element("search").value.trim().toLocaleLowerCase();
  const kind = labels[section] ? section : "";
  const items = videos.filter((item) =>
    (!kind || item.category === kind) &&
    [item.title, item.collection, item.source].some((value) => value.toLocaleLowerCase().includes(query))
  );
  element("disks").textContent = diskNames.length
    ? "● USB · " + diskNames.join(" · ") : "○ Aucun disque USB indexé";
  const cards = document.createDocumentFragment();
  for (const item of items) cards.append(videoCard(item));
  element("library").replaceChildren(cards);
  const message = loading ? "Chargement…" : catalogError;
  element("status").textContent = message || (items.length
    ? `${items.length} vidéo${items.length > 1 ? "s" : ""}`
    : query || kind ? "Aucun résultat."
    : "Branche un disque USB ou ajoute une vidéo au dossier du serveur.");
}

async function reloadCatalog(manual = false) {
  if (updateInFlight) return;
  updateInFlight = true;
  if (!lastCatalog) {
    loading = true;
    render();
  }
  let changed = loading;
  try {
    const response = await fetch("/api/catalog" + (manual ? "?refresh=1" : ""), { cache: "no-store" });
    if (!response.ok) throw new Error("Catalogue indisponible");
    const body = await response.text();
    if (body !== lastCatalog) {
      const catalog = JSON.parse(body);
      videos = catalog.videos;
      diskNames = catalog.disks;
      lastCatalog = body;
      changed = true;
    }
    changed ||= Boolean(catalogError);
    catalogError = "";
  } catch {
    changed ||= !catalogError;
    catalogError = "Le serveur est indisponible. La connexion sera réessayée automatiquement.";
  } finally {
    loading = false;
    updateInFlight = false;
    if (changed) render();
  }
}

const navigators = document.querySelectorAll("[data-section]");
const titles = { remote: "Films & séries", film: "Films", series: "Séries", anime: "Animés" };

function show(next) {
  if (section !== next) closePlayer();
  section = next;
  for (const control of navigators) control.setAttribute("aria-pressed", String(control.dataset.section === next));
  const stats = next === "stats";
  element("stats-panel").hidden = !stats;
  document.querySelector("main").classList.toggle("stats-open", stats);
  if (!stats) {
    element("heading").textContent = titles[next];
    element("shelf-title").textContent = next === "remote" ? "La vidéothèque" : titles[next] + " à l’affiche";
    element("search").value = "";
    render();
  }
  document.dispatchEvent(new CustomEvent("chillflix:section", { detail: next }));

}

const preferences = { theme: "cwute", motion: true, scenery: true, online: true, dim: false };

try {
  const saved = localStorage.getItem("chillflix.settings.v3");
  if (saved) {
    Object.assign(preferences, JSON.parse(saved));
  } else {
    const { motion, scenery, online, dim } = JSON.parse(localStorage.getItem("chillflix.settings.v2") || "{}");
    for (const [key, value] of Object.entries({ motion, scenery, online, dim })) {
      if (typeof value === "boolean") preferences[key] = value;
    }
  }
} catch {}
const themes = document.querySelectorAll("[data-theme-option]");

function applyPreferences() {
  document.body.dataset.theme = preferences.theme;
  document.body.classList.toggle("still", !preferences.motion);
  document.body.classList.toggle("no-scenery", !preferences.scenery);
  document.body.classList.toggle("dim", preferences.dim);
  element("light").setAttribute("aria-pressed", String(!preferences.dim));
  for (const key of ["motion", "scenery", "online"]) element(key).checked = preferences[key];
  for (const button of themes) button.setAttribute("aria-pressed", String(button.dataset.themeOption === preferences.theme));
  try { localStorage.setItem("chillflix.settings.v3", JSON.stringify(preferences)); } catch {}
}

for (const key of ["motion", "scenery", "online"]) {
  element(key).onchange = () => { preferences[key] = element(key).checked; applyPreferences(); };
}
for (const button of themes) button.onclick = () => { preferences.theme = button.dataset.themeOption; applyPreferences(); };
element("light").onclick = () => { preferences.dim = !preferences.dim; applyPreferences(); };
element("settings").onclick = () => element("settings-dialog").showModal();
fetch("/api/settings").then(response => response.ok ? response.json() : {}).then(config => {
  element("tmdb-credit").hidden = !config.tmdb;
}).catch(() => {});
applyPreferences();

let detailRequest = 0;
function artwork(target, url) {
  const picture = element(target);
  picture.hidden = !url;
  if (url) picture.src = url;
  else picture.removeAttribute("src");
  picture.onerror = () => { picture.hidden = true; };
}

async function openDetails(item, button) {
  const selected = ++detailRequest;
  const dialog = element("details-dialog");
  element("details-title").textContent = item.title;
  element("detail-type").textContent = [labels[item.category], item.year, item.episode, item.format].filter(Boolean).join(" · ");
  element("summary").textContent = "";
  element("details-status").textContent = "Recherche de la fiche…";
  element("detail-credit").hidden = true;
  artwork("detail-poster", "");
  artwork("detail-backdrop", "");
  element("detail-play").onclick = () => { dialog.close(); play(item, button); };
  dialog.showModal();
  try {
    const response = await fetch("/api/details/" + encodeURIComponent(item.id) + (preferences.online ? "?online=1" : ""));
    if (!response.ok) throw new Error("Fiche indisponible");
    const { details, message } = await response.json();
    if (selected !== detailRequest || !dialog.open) return;
    if (details.title) element("details-title").textContent = details.title;
    element("summary").textContent = details.summary || "";
    artwork("detail-poster", details.poster);
    artwork("detail-backdrop", details.backdrop);
    const credit = element("detail-credit");
    if (details.source) {
      credit.href = details.source;
      credit.textContent = details.provider === "TVmaze" ? "Source TVmaze · CC BY-SA" : "Source TMDB";
      credit.hidden = false;
    }
    element("details-status").textContent = message || (!details.summary && !details.poster ? "Aucun synopsis ni visuel disponible pour ce fichier." : "");
  } catch {
    if (selected === detailRequest && dialog.open) element("details-status").textContent = "Impossible de charger cette fiche.";
  }
}

const addDialog = element("add-dialog");
let uploading = false;

function openAdd(button) {
  if (section === "stats") show("remote");
  button.classList.remove("pop");
  window.requestAnimationFrame(() => button.classList.add("pop"));
  element("add-form").reset();
  element("upload-kind").value = labels[section] ? section : "auto";
  element("upload-status").textContent = "";
  element("upload-progress").hidden = true;
  addDialog.showModal();
}

function upload(file, category, progress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", "/api/upload?" + new URLSearchParams({ name: file.name, category }));
    request.setRequestHeader("X-ChillFlix-Upload", "1");
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.onprogress = (event) => { if (event.lengthComputable) progress(event.loaded / event.total); };
    request.onload = () => {
      if (request.status === 201) resolve();
      else {
        let message = "Le serveur a refusé le transfert.";
        try { message = JSON.parse(request.responseText).error || message; } catch {}
        reject(new Error(message));
      }
    };
    request.onerror = () => reject(new Error("La connexion au serveur a été interrompue."));
    request.send(file);
  });
}

element("add-form").onsubmit = async (event) => {
  event.preventDefault();
  if (uploading) return;
  const files = Array.from(element("pick").files);
  if (!files.length) return;
  uploading = true;
  const controls = element("add-form").querySelectorAll("input, select, button");
  for (const control of controls) control.disabled = true;
  addDialog.querySelector('form[method="dialog"] button').disabled = true;
  const progress = element("upload-progress");
  const category = element("upload-kind").value;
  const problems = [];
  progress.hidden = false;
  progress.value = 0;
  for (const [index, file] of files.entries()) {
    element("upload-status").textContent = `Transfert ${index + 1}/${files.length} · ${file.name}`;
    try { await upload(file, category, fraction => { progress.value = 100 * (index + fraction) / files.length; }); }
    catch (error) { problems.push(`${file.name} : ${error.message}`); }
  }
  uploading = false;
  for (const control of controls) control.disabled = false;
  addDialog.querySelector('form[method="dialog"] button').disabled = false;
  progress.value = 100;
  if (problems.length) {
    element("upload-status").textContent = problems.join("\n");
  } else {
    addDialog.close();
  }
  reloadCatalog(true);
  window.setTimeout(() => reloadCatalog(), 5500);
};

addDialog.addEventListener("cancel", event => { if (uploading) event.preventDefault(); });
for (const id of ["add", "add-shelf"]) element(id).onclick = () => openAdd(element(id));
for (const button of navigators) button.onclick = () => show(button.dataset.section);
element("reload").onclick = () => {
  reloadCatalog(true);
  window.setTimeout(() => reloadCatalog(), 5500);
};
element("search").addEventListener("input", render);
reloadCatalog();
window.setInterval(() => { if (!document.hidden) reloadCatalog(); }, 7000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) reloadCatalog(); });
