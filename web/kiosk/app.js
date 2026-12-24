const $ = (id) => document.getElementById(id);
const PLAY = "M7 4l13 8-13 8z";
const PAUSE = "M6 4h4v16H6zM14 4h4v16h-4z";

let state = null;
let draggingVolume = false;

async function send(method, path, body) {
  const response = await fetch(`/api/${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  });
  if (!response.ok) console.error(path, response.status);
}

function show(screen) {
  $("lists").hidden = screen !== "lists";
  $("now").hidden = screen !== "now";
}

function message() {
  if (!state?.connected) return "Egy pillanat, a lejátszó még indul…";
  if (!state.logged_in) return "Nyisd meg a Spotifyt a telefonon, és válaszd ki a Zenedobozt az eszközök között.";
  return "";
}

function render() {
  const text = message();
  $("message").hidden = !text;
  $("message").textContent = text;
  if (!state) return;

  const { track } = state;
  const playing = state.status === "playing" || state.status === "buffering";
  $("mini").hidden = !track;
  $("mini-title").textContent = track?.title ?? "";
  $("title").textContent = state.stopped_at_end ? "Vége a listának" : (track?.title ?? "");
  $("artist").textContent = state.stopped_at_end ? "A lejátszás gomb elölről kezdi." : (track?.artist ?? "");
  $("cover").hidden = !track?.cover;
  $("cover-empty").hidden = Boolean(track?.cover);
  if (track?.cover && $("cover").src !== track.cover) $("cover").src = track.cover;

  $("toggle").setAttribute("aria-label", playing ? "Szünet" : "Lejátszás");
  $("toggle").querySelector("path").setAttribute("d", playing ? PAUSE : PLAY);

  $("volume").max = state.max_volume;
  if (!draggingVolume) $("volume").value = state.volume;
  document.querySelector(`[name="list-end"][value="${state.list_end}"]`).checked = true;

  for (const button of document.querySelectorAll(".playlist")) {
    button.classList.toggle("current", Boolean(track) && button.dataset.uri === state.context_uri);
  }
}

async function loadPlaylists() {
  const playlists = await (await fetch("/api/playlists")).json();
  if (!playlists.length) $("playlists").textContent = "Még nincs beállított lista.";
  for (const playlist of playlists) {
    const button = document.createElement("button");
    button.className = "playlist";
    button.dataset.uri = playlist.uri;
    if (playlist.cover) {
      const image = document.createElement("img");
      image.src = playlist.cover;
      image.alt = "";
      button.append(image);
    }
    button.append(playlist.name);
    button.addEventListener("click", () => {
      send("POST", "play", { uri: playlist.uri });
      show("now");
    });
    $("playlists").append(button);
  }
  render();
}

function listen() {
  const socket = new WebSocket(`ws://${location.host}/api/events`);
  socket.addEventListener("message", (event) => {
    state = JSON.parse(event.data);
    render();
  });
  socket.addEventListener("close", () => {
    state = null;
    render();
    setTimeout(listen, 2000);
  });
}

$("mini").addEventListener("click", () => show("now"));
$("back").addEventListener("click", () => show("lists"));
$("previous").addEventListener("click", () => send("POST", "previous"));
$("next").addEventListener("click", () => send("POST", "next"));
$("toggle").addEventListener("click", () => {
  const playing = state.status === "playing" || state.status === "buffering";
  send("POST", playing ? "pause" : "resume");
});
$("volume").addEventListener("input", () => { draggingVolume = true; });
$("volume").addEventListener("change", () => {
  draggingVolume = false;
  send("PUT", "volume", { volume: Number($("volume").value) });
});
$("list-end").addEventListener("change", (event) => {
  send("PUT", "list-end", { list_end: event.target.value });
});

render();
loadPlaylists();
listen();
