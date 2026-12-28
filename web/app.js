const $ = id => document.getElementById(id);
const COLS = 7, ROWS = 6;
let seat = null, state = { moves: [], phase: "door" }, feed = null, muted = false, hasVoice = false, player;
try { player = localStorage.player ||= crypto.randomUUID(); $("name").value = localStorage.name || ""; }
catch { player = crypto.randomUUID(); }

/* ---- his face ---- */
const FACES = {
  smug:     ["M108 74l46 8", "M206 76q22-16 46-6", "M150 154q34 14 62-10"],
  grumpy:   ["M108 72l46 16", "M206 88l46-16", "M146 160q34-16 68 0"],
  worried:  ["M108 84l44-16", "M208 68l44 16", "M146 156q9-12 17 0t17 0 17 0 17 0"],
  innocent: ["M108 66q22-12 46-2", "M206 64q24-10 46 2", "M164 152q16 14 32 0"],
  caught:   ["M108 62q22-14 46 0", "M206 62q24-14 46 0", "M162 154a18 14 0 1 0 36 0a18 14 0 1 0-36 0"],
  furious:  ["M106 66l50 26", "M204 92l50-26", "M142 166q38-34 76 0z"],
  winning:  ["M108 68q22-14 46-2", "M206 66q24-12 46 2", "M140 140q40 48 80 0z"],
};
function mood(m) {
  document.body.dataset.mood = m;
  const f = FACES[m] || FACES.smug;
  ["browL", "browR", "mouth"].forEach((id, i) => $(id).setAttribute("d", f[i]));
}
function look(dx, dy) { if (state.phase !== "dark") document.querySelectorAll(".pupil").forEach(p => p.style.transform = `translate(${dx}px,${dy}px)`); }
addEventListener("pointermove", e => look((e.clientX / innerWidth - .5) * 16, (e.clientY / innerHeight - .3) * 9));

/* ---- sound ---- */
let ctx, voice = new Audio(), hush;
function tone(freq, len, type = "sine", vol = .15, to = freq) {
  if (muted || !ctx) return;
  const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime;
  o.type = type; o.frequency.setValueAtTime(freq, t); o.frequency.exponentialRampToValueAtTime(to, t + len);
  g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.001, t + len);
  o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + len);
}
const clack = () => { tone(420, .07, "triangle", .3, 180); setTimeout(() => tone(300, .06, "triangle", .18, 140), 80); };
function talk(on) { document.body.classList.toggle("talking", on); }
function say(line) {
  mood(line.mood);
  $("bubble").textContent = line.text; $("bubble").hidden = false;
  clearTimeout(hush); talk(true);
  hush = setTimeout(() => talk(false), 600 + line.text.length * 45);
  voice.pause();
  if (!hasVoice || muted) return;
  voice.src = `/voice/${line.voice}.mp3`;
  voice.onended = () => talk(false);
  voice.play().catch(() => {});
}

/* ---- the board ---- */
for (let c = 0; c < COLS; c++) {
  const b = document.createElement("button");
  b.className = "col"; b.disabled = true;
  b.innerHTML = '<span class="hole"></span>'.repeat(ROWS);
  b.onclick = () => post("move", { col: c });
  $("board").append(b);
}
function stack(moves) {
  const g = Array.from({ length: COLS }, () => []);
  for (const m of moves) if (m.col !== null) g[m.col].push(m.who);
  return g;
}
function draw(next, wasDark) {
  const old = stack(state.moves), now = stack(next.moves);
  [...$("board").children].forEach((b, c) => {
    [...b.children].forEach((h, r) => {
      const who = now[c][r], had = old[c][r];
      if (who === had && (h.firstChild || !who)) return;
      h.innerHTML = who ? `<i class="disc ${who === "you" ? "you" : "his"}" style="--fall:${ROWS - r}"></i>` : "";
      if (who && !wasDark && next.phase !== "dark") { h.firstChild.classList.add(restoring ? "back" : "drop"); if (!restoring) setTimeout(clack, 90 + (ROWS - r) * 50); }
    });
    b.disabled = next.phase !== "you" || now[c].length >= ROWS;
    b.setAttribute("aria-label", `Column ${c + 1}: ${now[c].map(w => w === "you" ? "yours" : "his").join(", ") || "empty"}`);
  });
  document.querySelectorAll(".disc.line").forEach(d => d.classList.remove("line"));
  for (const [c, r] of next.line || []) $("board").children[c].children[r].firstChild?.classList.add("line");
}
let restoring = false;
function show(next) {
  const wasDark = state.phase === "dark";
  if (next.phase === "dark" && !wasDark) tone(180, .5, "sawtooth", .12, 30);
  if (next.phase !== "dark" && wasDark) tone(60, .25, "sawtooth", .08, 130);
  draw(next, wasDark);
  state = next; restoring = false;
  document.body.dataset.phase = next.phase;
  $("turn").textContent = { you: "Your turn", him: "He's thinking", dark: "Power cut", over: "Game over" }[next.phase];
  $("accuse").disabled = $("words").disabled = next.phase !== "you";
  $("shout").disabled = next.phase !== "you" && !recording;
  $("strikes").textContent = `Caught ${next.strikes} of 2`;
  if (next.phase === "over") setTimeout(finish, 2600);
}

/* ---- receipts ---- */
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour12: false });
const col = m => `column ${m.col + 1}`;
function slip(p, title, verdict) {
  const rows = [
    [clock(p.saved_at), `He saves the board's computer. Checkpoint ${p.checkpoint}`],
    [clock(p.his_first.at), `He plays ${col(p.his_first)}`],
    [clock(p.your_disc.at), `You play ${col(p.your_disc)}`],
    [clock(p.restored_at), `<span class="hot">He restores the checkpoint.</span> Back in ${p.seconds} s`],
    ["Discs", `${p.disk_before} on disk before, ${p.disk_after} after`],
    ["Boot", `${p.boot_before} before, ${p.boot_after} after`],
    [clock(p.his_second.at), `He plays ${col(p.his_second)} instead`]];
  if (p.studied) rows.unshift(["Before", `He reads his old cases in Box: ${p.studied.join(", ")}`]);
  const why = document.createElement("q"); why.textContent = p.thought || "";
  return `<div class="slip"><h3>${title}</h3><dl>${rows.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>${p.thought ? `<p class="why">What he was thinking: ${why.outerHTML}</p>` : ""}${verdict ? `<p>${verdict}</p>` : ""}</div>`;
}
function proof(e) {
  restoring = true;
  $("paper").innerHTML = slip(e.proof, "You caught him", e.strikes > 1 ? "That's twice. He is out." : "Your disc is back. Catch him once more and you win.");
  if (e.filing) $("paper").firstChild.insertAdjacentHTML("beforeend", `<p id="filed">Filing it in the evidence locker…</p>`);
  $("receipt").showModal();
  tone(700, .1, "square", .08); setTimeout(() => tone(1050, .2, "square", .08), 110);
}
function filed(e) {
  const p = $("filed");
  if (!p) return;
  if (!e.case) return p.remove();
  p.textContent = `Filed in Box as case ${e.case}. He can't rewind that. `;
  if (e.url) p.append(Object.assign(document.createElement("a"), { href: e.url, target: "_blank", rel: "noopener", textContent: "Open the case file" }));
}
/* He reads his old cases, and you can see which one is on his mind. */
function study(cases) {
  const c = cases[0], p = $("study"), b = document.createElement("b"), q = document.createElement("q"), more = cases.length - 1;
  b.textContent = `He is studying case ${c.case}`; q.textContent = c.excuse;
  p.replaceChildren(b, " Excuse that failed: ", q, more ? ` He has read ${more} more. ` : " ");
  if (c.url) p.append(Object.assign(document.createElement("a"), { href: c.url, target: "_blank", rel: "noopener", textContent: "Read it" }));
  p.hidden = false; p.classList.remove("new"); void p.offsetWidth; p.classList.add("new");
}
$("closeReceipt").onclick = () => $("receipt").close();

function finish() {
  if (state.phase !== "over" || !state.result || $("end").open) return;
  if ($("receipt").open) return void ($("receipt").onclose = () => { $("receipt").onclose = null; finish(); });
  const r = state.result, n = r.missed.length;
  $("endTitle").textContent = r.why === "caught" ? "You caught him twice" : { you: "You beat him", him: "He won", nobody: "Nobody won" }[r.who];
  $("endText").textContent = r.why === "broken" ? "His computer broke for real this time. Sorry. Please start again."
    : n ? `He cheated ${n === 1 ? "once" : n + " times"} and you missed it. Here ${n === 1 ? "is the receipt" : "are the receipts"}.`
    : r.caught ? "Nothing got past you." : "He played it straight, for once.";
  $("missed").innerHTML = r.missed.map((p, i) => slip(p, n > 1 ? `Cheat ${i + 1} you missed` : "What you missed")).join("");
  $("end").showModal(); $("end").scrollTop = 0;
}
$("again").onclick = () => { $("end").close(); sit(); };

/* ---- talking to him ---- */
async function post(what, extra = {}, lock = true) {
  if (what !== "sit" && lock) document.querySelectorAll(".col").forEach(b => b.disabled = true);
  const r = await fetch(`/api/${what}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...seat, ...extra }) }).catch(() => null);
  const body = r ? await r.json().catch(() => ({})) : {};
  if (r?.status === 404 && what !== "sit") return leave("Your seat was given away. Sit down again to play.");
  if (!r?.ok && what !== "sit" && lock) draw(state, true);
  return { ok: !!r?.ok, ...body };
}
function leave(why) { feed?.close(); seat = null; $("end").close(); $("receipt").close(); $("note").textContent = why; if (!$("door").open) $("door").showModal(); }
async function sit() {
  $("note").textContent = "Pulling up a chair…";
  hasVoice = (await fetch("/api/room").then(r => r.json()).catch(() => ({}))).voice;
  const name = $("name").value.trim();
  const r = await post("sit", { name, player });
  if (!r.ok) return leave(r.wait ? `Someone else is playing him. Try again in about ${r.wait} seconds.` : "He isn't answering. Try again in a moment.");
  seat = { game: r.game, token: r.token };
  $("door").close(); $("controls").hidden = false; $("shout").hidden = !(hasVoice && navigator.mediaDevices && window.MediaRecorder);
  state = { moves: state.moves, phase: "him" };
  listen();
}
let last, heard = 0, stalls = 0;
function listen() {
  feed?.close(); heard = Date.now();
  feed = new EventSource(`/api/events?${new URLSearchParams(seat)}`);
  feed.onmessage = m => {
    heard = Date.now();
    const e = JSON.parse(m.data);
    if (e.type === "state") show(e);
    if (e.type === "say" && last !== e.voice + state.moves.length) { last = e.voice + state.moves.length; say(e); }
    if (e.type === "proof") proof(e);
    if (e.type === "filed") filed(e);
    if (e.type === "study") study(e.cases);
    if (e.type === "left") leave("You were away for a while, so your seat was given up. Sit down again to play.");
  };
  feed.onerror = () => { if (feed.readyState === 2) leave("You lost your seat. Sit down again to play."); };
}
// If his turn goes quiet, the connection has stalled. A new one starts with the whole board.
setInterval(() => {
  if (seat && ["him", "dark"].includes(state.phase) && Date.now() - heard > 6000) { document.body.dataset.stalls = ++stalls; listen(); }
}, 1000);
$("sit").onsubmit = e => {
  e.preventDefault();
  ctx ||= new AudioContext(); voice.play().catch(() => {});
  try { localStorage.name = $("name").value.trim(); } catch {}
  sit();
};
$("accuse").onclick = () => { $("accuse").disabled = true; post("accuse"); };
$("mute").onclick = () => { muted = !muted; voice.pause(); $("mute").textContent = muted ? "Sound off" : "Sound on"; $("mute").setAttribute("aria-pressed", muted); };

/* ---- saying things to him ---- */
const HINTS = ["Where did my disc go?", "Are you nervous?", "You look worried.", "Is that your best move?", "Why did the lights go out?"];
let hint = 0, recording = null;
function idleWords() { $("words").placeholder = `Say something, like “${HINTS[hint++ % HINTS.length]}”`; }
function answered(r, words) {
  if (r?.result === "accused" || r?.result === "answering") $("words").placeholder = `You: ${words}`;
  else { idleWords(); if (r?.result === "nothing") { $("bubble").textContent = "Speak up. I can't hear you."; $("bubble").hidden = false; } }
}
$("words").oninput = () => { $("send").hidden = !$("words").value.trim(); };
$("talk").onsubmit = async e => {
  e.preventDefault();
  const words = $("words").value.trim();
  if (!words || state.phase !== "you") return;
  $("words").value = ""; $("send").hidden = true;
  answered(await post("say", { words }, false), words);
};
$("shout").onclick = async () => {
  if (recording) return recording.stop();
  const b = $("shout"); let mic;
  try { mic = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { b.hidden = true; return; }
  voice.pause(); talk(false);
  const rec = recording = new MediaRecorder(mic), parts = [];
  b.textContent = "Listening…"; b.classList.add("on");
  // Stop by itself once you have said something and gone quiet.
  const ear = ctx.createAnalyser(), wave = new Float32Array(1024), from = Date.now();
  ctx.createMediaStreamSource(mic).connect(ear); let loud = 0;
  const watch = setInterval(() => {
    ear.getFloatTimeDomainData(wave);
    const level = Math.sqrt(wave.reduce((n, x) => n + x * x, 0) / wave.length), now = Date.now();
    if (level > .02) loud = now;
    if ((loud && now - loud > 1000) || now - from > (loud ? 8000 : 5000)) { if (rec.state === "recording") rec.stop(); }
  }, 100);
  rec.ondataavailable = e => parts.push(e.data);
  rec.onstop = async () => {
    clearInterval(watch); recording = null; mic.getTracks().forEach(t => t.stop());
    b.classList.remove("on"); b.textContent = "One moment…"; b.disabled = true;
    const r = await fetch(`/api/listen?${new URLSearchParams(seat)}`, { method: "POST", headers: { "Content-Type": rec.mimeType }, body: new Blob(parts) }).then(r => r.json()).catch(() => ({}));
    b.textContent = "Talk to him"; b.disabled = state.phase !== "you";
    answered(r, r.heard);
  };
  rec.start();
};
idleWords();
$("door").oncancel = $("end").oncancel = e => e.preventDefault();
mood("smug"); $("door").showModal();
