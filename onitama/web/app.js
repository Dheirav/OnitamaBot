"use strict";
// The server owns the rules. This file draws the state it sends and asks for moves.

const FILES = "abcde";
const $ = (id) => document.getElementById(id);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const store = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage can be blocked, the page works without it */ } },
};
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

let S = null;                          // the latest state from the server
let sel = { card: null, src: null };   // what the player has chosen so far this turn
let hover = null;                      // card under the pointer or focus, for the preview
let pinned = null;                     // card a tap pinned for preview
let busy = false;
let flipPref = store.get("flip", "1") === "1";   // face the player to move, on unless switched off
const squares = {};                    // "c3" -> its button, created once so focus survives repaints

// ---------- server calls ----------
async function api(path, body) {
  busy = true; paint();
  try {
    const res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.statusText);
    return data;
  } catch (e) {
    toast(e instanceof TypeError
      ? "Could not reach the game server. Start it again with: python3 -m onitama web"
      : cap(e.message) + ".");
    return null;
  } finally { busy = false; }
}

let toastTimer;
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 5000);
}

// Against the computer the page shows your move at once, then asks for the reply, which takes about a second.
async function computerTurn() {
  const data = await api("/api/computer", {});
  if (data) setState(data, true); else paint();
}
async function play(card, src, dst) {
  const data = await api("/api/move", { card, src, dst });
  if (data) setState(data, true); else paint();
  if (data && data.engineToMove) await computerTurn();
}
async function undo() {
  if (busy || !S || !S.history.length) return;
  const data = await api("/api/undo", {});
  if (data) setState(data, false); else paint();
}
async function newGame() {
  const mode = $("opp-mode").value, human = $("human-side").value;
  store.set("mode", mode); store.set("human", human);
  const data = await api("/api/new", { mode, human });
  if (data) setState(data, false); else paint();
  if (data && data.engineToMove) await computerTurn();
}

// ---------- building ----------
function buildBoard() {
  const board = $("board");
  for (let r = 1; r <= 5; r++) {
    for (let f = 0; f < 5; f++) {
      const id = FILES[f] + r;
      const b = document.createElement("button");
      b.type = "button"; b.className = "sq"; b.dataset.sq = id;
      const coord = document.createElement("i"); coord.className = "coord"; coord.setAttribute("aria-hidden", "true");
      b.append(coord);
      b.addEventListener("click", () => onSquare(id));
      squares[id] = b; board.append(b);
    }
  }
}

// Against the computer the board always faces you. With two people it faces whoever is to move, unless switched off.
const viewer = () => (S.mode === "computer" ? S.human : S.turn);
const yourTurn = () => !S.over && S.turn === viewer();
function isFlipped() {
  if (!S) return false;
  return S.mode === "computer" ? S.human === "blue" : flipPref && S.turn === "blue" && !S.over;
}

function ownerOf(card) {
  if (S.hands.red.includes(card)) return "red";
  if (S.hands.blue.includes(card)) return "blue";
  return S.turn;  // the spare is read from the seat of the player who will take it
}

// A card is drawn the way it is printed: the owner's forward is always the top of the card and the owner's right is
// the card's right, whichever colour holds it and whichever way the board is turned. So Boar always reads as forward,
// left and right. (The dashed preview on the board is separate and is drawn where the pawns really land.)
function patternCells(moves) {
  const cells = [];
  for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
    if (i === 2 && j === 2) { cells.push("o"); continue; }
    const forward = 2 - i, right = j - 2;
    cells.push(moves.some((m) => m[0] === forward && m[1] === right) ? "x" : ".");
  }
  return cells;
}

function cardButton(name, owner, idx, mine) {
  const info = S.cards[name];
  const el = document.createElement("button"); el.type = "button"; el.className = "card";
  el.dataset.name = name; el.dataset.tint = info.tint;
  if (mine) el.dataset.mine = "1";
  el.setAttribute("aria-label", `${name}, ${owner ? owner + "'s card" : "spare card"}${mine ? `, key ${idx + 1}` : ""}`);
  const pat = document.createElement("span"); pat.className = "pat";
  for (const c of patternCells(info.moves)) { const i = document.createElement("i"); if (c !== ".") i.className = c; pat.append(i); }
  const bar = document.createElement("span"); bar.className = "bar";
  const nm = document.createElement("span"); nm.className = "name"; nm.textContent = name;
  const chg = document.createElement("span"); chg.className = "chg"; chg.textContent = "Deselect";
  const stamp = document.createElement("span"); stamp.className = "stamp"; stamp.dataset.st = info.stamp;
  stamp.title = `Start stamp: if this card is turned over at the start of a game, ${info.stamp} moves first`;
  bar.append(nm, chg, stamp);
  el.append(pat, bar);
  if (mine && !S.over) { const k = document.createElement("span"); k.className = "key"; k.textContent = String(idx + 1); el.append(k); }
  el.addEventListener("click", () => onCard(name, mine));
  el.addEventListener("mouseenter", () => { hover = name; paint(); });
  el.addEventListener("mouseleave", () => { hover = null; paint(); });
  el.addEventListener("focus", () => { hover = name; paint(); });
  el.addEventListener("blur", () => { hover = null; paint(); });
  return el;
}

function heading(el, text, owner, extra) {
  el.replaceChildren();
  const dot = document.createElement("i"); const label = document.createElement("span"); label.textContent = text;
  el.append(dot, label);
  if (owner) el.dataset.o = owner; else delete el.dataset.o;
  if (extra) { const b = document.createElement("b"); b.textContent = extra; el.append(b); }
}

// Layout as sketched: the player not on the move at the top, the spare in the middle, the player on the move at the bottom.
function buildCards() {
  const mover = S.turn, me = viewer(), other = me === "red" ? "blue" : "red", vs = S.mode === "computer";
  const mine = yourTurn();
  $("hand-mine").toggleAttribute("data-mover", mine);
  const otherState = S.over ? "" : S.turn === other ? (vs ? "thinking" : "your move") : "waiting";
  heading($("opp-h"), vs ? `Computer's cards` : `${cap(other)}'s cards`, other, otherState);
  heading($("mine-h"), vs ? `Your cards` : `${cap(me)}'s cards`, me, S.over ? "" : mine ? "your move" : "waiting");
  $("opp-cards").replaceChildren(...S.hands[other].map((n, i) => cardButton(n, other, i, false)));
  $("mine-cards").replaceChildren(...S.hands[me].map((n, i) => cardButton(n, me, i, mine)));
  const spare = cardButton(S.spare, null, 0, false);
  const note = document.createElement("p"); note.className = "spare-note";
  note.textContent = S.over ? "" : `${cap(mover)} takes this after moving. The card ${mover} plays takes its place.`;
  $("spare-cards").replaceChildren(spare, note);
}

function buildRecord() {
  const ol = $("record"); ol.replaceChildren();
  S.history.forEach((h, idx) => {
    const li = document.createElement("li"); li.dataset.o = h.side;
    if (idx === S.history.length - 1) li.setAttribute("aria-current", "true");
    const n = document.createElement("span"); n.textContent = h.n;
    const dot = document.createElement("i");
    const t = document.createElement("span"); t.textContent = h.text;
    if (h.captured) { const s = document.createElement("small"); s.textContent = "captures the " + h.captured; t.append(s); }
    li.append(n, dot, t); ol.append(li);
  });
  ol.scrollTop = ol.scrollHeight;
  const empty = $("record-empty");
  empty.hidden = S.history.length > 0;
  empty.textContent = `No moves yet. ${cap(S.firstMover)} moves first: the spare card, ${S.spare}, has a ${S.cards[S.spare].stamp} stamp.`;
}

// ---------- state ----------
function setState(data, animate) {
  const prevLen = S ? S.history.length : 0;
  const hadFocus = document.activeElement && document.activeElement.closest && document.activeElement.closest(".hands, .board");
  S = data; sel = { card: null, src: null }; hover = null; pinned = null;
  buildCards(); buildRecord(); paint();
  if (hadFocus) document.querySelector(".card[data-mine]:not(:disabled)")?.focus({ preventScroll: true });
  if (animate && data.last && data.history.length === prevLen + 1 && !reduceMotion.matches) slide(data.last.src, data.last.dst);
}

// Ease the piece from where it was to where it is now. It plays once per move and never blocks input.
function slide(from, to) {
  const piece = squares[to].querySelector(".piece"); if (!piece) return;
  const a = squares[from].getBoundingClientRect(), b = squares[to].getBoundingClientRect();
  piece.animate([{ transform: `translate(${a.left - b.left}px, ${a.top - b.top}px)` }, { transform: "none" }],
    { duration: 180, easing: "cubic-bezier(0.23, 1, 0.32, 1)" });
}

// ---------- interaction ----------
function onCard(name, mine) {
  if (busy) return;
  if (mine) {
    if (S.over) return;
    if (S.mustPass) { play(name, null, null); return; }
    sel = sel.card === name ? { card: null, src: null } : { card: name, src: null };
    pinned = null;
  } else {
    pinned = pinned === name ? null : name;
  }
  paint();
}

function onSquare(id) {
  const role = squares[id].dataset.role;
  if (!role || busy || S.over) return;
  if (role === "movable" || role === "other") sel.src = id;
  else if (role === "selected") sel.src = null;
  else if (role === "dest") { play(sel.card, sel.src, id); return; }
  paint();
}

// A drawn crown marks the Master, so it never relies on colour or a letter alone.
function crownSvg() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 14"); svg.setAttribute("class", "crown"); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M1 13 L3 3 L8 8 L12 1 L16 8 L21 3 L23 13 Z"); path.setAttribute("fill", "currentColor");
  svg.append(path); return svg;
}

// ---------- painting: updates what is there, never rebuilds the board ----------
function bandText() {
  const vs = S.mode === "computer";
  const T = vs ? (S.turn === S.human ? "Your move" : "Computer") : cap(S.turn);
  if (S.over) return [S.resultText, vs ? "Undo takes back your last move and the reply, or start a new game." : "Undo takes back the last move, or start a new game."];
  if (vs && S.turn !== S.human) {
    return ["Computer is thinking…", "It looks several moves ahead and answers in about a second. Your move is already made."];
  }
  if (S.mustPass) return [`${T}: no legal move`, "Choose one of your two cards to swap. That is your pass."];
  if (!sel.card) return [`${T}: pick a card`, "Click one of your cards or press 1 or 2. Hover or tap any card to see where it can go."];
  if (!sel.src) return [`${T}: pick a pawn`, `${sel.card} selected. Pick a pawn with a gold frame. A number shows how many pawns reach a square.`];
  return [`${T}: pick a square`, `${sel.card} from ${sel.src}. Green squares are where it can go, and a red ring marks a capture.`];
}

function paint() {
  if (!S) return;
  const flipped = isFlipped();
  $("mat").toggleAttribute("data-flipped", !!flipped);
  const [h, sub] = bandText();
  $("instruction").textContent = h; $("sub").textContent = sub;
  const who = S.over ? (S.result === "draw" ? null : S.result) : S.turn;
  const disc = $("mover"); disc.hidden = !who;
  if (who) { disc.dataset.o = who; disc.textContent = who === "red" ? "R" : "B"; }

  // what to show on the board
  const legal = S.legal;
  const selectMode = !!sel.card && !S.over;  // the choice stays on the board while another card is previewed
  const previewCard = hover && hover !== sel.card ? hover : (!sel.card ? pinned : null);
  const cardMoves = selectMode ? legal.filter((m) => m.card === sel.card) : [];
  const movable = new Set(cardMoves.map((m) => m.src));
  const dests = new Map(cardMoves.filter((m) => m.src === sel.src).map((m) => [m.dst, m.capture]));
  const selCount = new Map(), pvCount = new Map();
  if (selectMode && !sel.src) for (const m of cardMoves) selCount.set(m.dst, (selCount.get(m.dst) || 0) + 1);
  if (previewCard) for (const r of S.reach[previewCard] || []) pvCount.set(r.dst, (pvCount.get(r.dst) || 0) + 1);
  const pv = previewCard ? ownerOf(previewCard) : null;
  const pieceAt = Object.fromEntries(S.pieces.map((p) => [p.sq, p]));
  const bottomRank = flipped ? 5 : 1, leftFile = flipped ? "e" : "a";

  for (let f = 0; f < 5; f++) for (let r = 1; r <= 5; r++) {
    const id = FILES[f] + r, el = squares[id], p = pieceAt[id];
    el.style.gridColumn = flipped ? 5 - f : f + 1;
    el.style.gridRow = flipped ? r : 6 - r;
    el.toggleAttribute("data-last", !!S.last && (id === S.last.src || id === S.last.dst));
    // small coordinates on the left and bottom edges only
    el.querySelector(".coord").textContent = r === bottomRank ? FILES[f] + (FILES[f] === leftFile ? r : "") : FILES[f] === leftFile ? String(r) : "";

    let role = null;
    if (selectMode) {
      if (sel.src) role = id === sel.src ? "selected" : dests.has(id) ? "dest" : movable.has(id) ? "other" : null;
      else role = movable.has(id) ? "movable" : null;
    }
    if (role) el.dataset.role = role; else delete el.dataset.role;
    if (role === "dest" && dests.get(id)) el.dataset.capture = "1"; else delete el.dataset.capture;
    el.disabled = !role || busy || S.over;

    const n = selCount.get(id) || 0, pn = pvCount.get(id) || 0;
    el.style.setProperty("--n", Math.min(n, 4)); el.style.setProperty("--pn", Math.min(pn, 4));
    if (selectMode && n && role !== "dest") el.dataset.reach = n; else delete el.dataset.reach;
    if (previewCard && pn) { el.dataset.preview = pn; el.dataset.pv = pv; } else { delete el.dataset.preview; delete el.dataset.pv; }
    const bn = n && role !== "dest" ? n : pn;
    let badge = el.querySelector(".n");
    if (bn >= 2 && role !== "dest") {
      if (!badge) { badge = document.createElement("i"); badge.className = "n"; badge.setAttribute("aria-hidden", "true"); el.append(badge); }
      badge.textContent = "×" + bn;
    } else if (badge) badge.remove();

    let piece = el.querySelector(".piece");
    if (p) {
      if (!piece) { piece = document.createElement("span"); piece.className = "piece"; el.prepend(piece); }
      piece.dataset.o = p.owner;
      let letter = piece.querySelector(".ltr");
      if (!letter) { letter = document.createElement("span"); letter.className = "ltr"; piece.append(letter); }
      letter.textContent = p.owner === "red" ? "R" : "B";
      piece.toggleAttribute("data-master", p.master);
      const crown = piece.querySelector(".crown");
      if (p.master && !crown) piece.prepend(crownSvg());
      else if (!p.master && crown) crown.remove();
    } else if (piece) piece.remove();

    const what = p ? `${p.owner} ${p.master ? "Master" : "Student"}` : "empty";
    const act = role === "movable" ? ", can move" : role === "other" ? ", can move instead" : role === "selected" ? ", selected" : role === "dest" ? (dests.get(id) ? ", capture here" : ", move here") : "";
    el.setAttribute("aria-label", `${id}, ${what}${act}`);
  }

  // cards
  document.querySelectorAll(".card").forEach((el) => {
    const name = el.dataset.name, isMine = !!el.dataset.mine;
    el.setAttribute("aria-pressed", String(isMine ? sel.card === name : pinned === name));
    el.disabled = isMine && (busy || S.over);
  });

  $("undo").disabled = busy || !S.history.length;
  const vs = S.mode === "computer";
  $("flip").setAttribute("aria-pressed", String(flipPref));
  $("flip").disabled = vs;
  $("flip").title = vs ? "Against the computer the board always faces you" : "Turn the board to face the player to move";
  $("undo").title = vs ? "Take back your last move and the computer's reply (U)" : "Take back the last move (U)";
  const saved = $("saved");
  saved.hidden = !S.recordFile;
  saved.textContent = S.recordFile ? `This game is being saved to ${S.recordFile}` : "";
  const note = $("repeat-note");
  note.hidden = S.repeats < 2 || S.over;
  note.textContent = `This exact position has now occurred ${S.repeats} times. At ${S.repeatLimit} it is a draw.`;
  $("board").setAttribute("aria-busy", String(busy));
}

// ---------- controls ----------
$("undo").addEventListener("click", undo);
let confirmTimer;
$("new").addEventListener("click", (e) => {
  const b = e.currentTarget;
  if (S && S.history.length && !S.over && !b.dataset.confirm) {
    b.dataset.confirm = "1"; b.textContent = "Start over? Click again";
    confirmTimer = setTimeout(() => { delete b.dataset.confirm; b.textContent = "New game"; }, 3500);
    return;
  }
  clearTimeout(confirmTimer); delete b.dataset.confirm; b.textContent = "New game";
  newGame();
});
$("flip").addEventListener("click", () => {
  flipPref = !flipPref; store.set("flip", flipPref ? "1" : "0");
  if (S) { buildCards(); paint(); }
});
$("rules").addEventListener("toggle", (e) => store.set("rules", e.target.open ? "1" : "0"));

addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || (e.target.closest && e.target.closest("select, input, textarea"))) return;
  if (e.key === "Escape") { sel = { card: null, src: null }; pinned = null; paint(); }
  else if (e.key === "u" || e.key === "U") undo();
  else if ((e.key === "1" || e.key === "2") && S && yourTurn() && !busy) {
    const name = S.hands[viewer()][Number(e.key) - 1];
    if (name) onCard(name, true);
  }
});

// ---------- start ----------
$("rules").open = store.get("rules", "0") === "1";
$("opp-mode").addEventListener("change", () => { $("human-side").disabled = $("opp-mode").value !== "computer"; });
buildBoard();
(async () => {
  // ?seed=3 deals a repeatable game, handy for demos
// The mat picture may be absent. Then the board is drawn by the stylesheet, not left without squares.
const matImg = document.querySelector(".mat-img");
const drawPlainMat = () => { $("mat").setAttribute("data-plain", ""); matImg.hidden = true; };
matImg.addEventListener("error", drawPlainMat);
if (matImg.complete && !matImg.naturalWidth) drawPlainMat();

  const seed = new URLSearchParams(location.search).get("seed");
  let data;
  if (seed !== null && /^\d+$/.test(seed)) { data = await api("/api/new", { seed: Number(seed) }); history.replaceState(null, "", location.pathname); }
  else data = await api("/api/state");
  if (data) {
    // The selects describe the next game, and start from this one.
    $("opp-mode").value = data.mode;
    $("human-side").value = data.human || store.get("human", "red");
    $("human-side").disabled = data.mode !== "computer";
    if (!data.engineAvailable) {
      $("opp-mode").querySelector('[value="computer"]').disabled = true;
      $("opp-mode").title = "The computer player is not built. Run: cd rust && cargo build --release";
    }
    setState(data, false);
    if (data.engineToMove) await computerTurn();
  }
})();
