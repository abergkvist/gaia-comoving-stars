// Kameraresa genom datan. Fristående: ta bort filen och <script src="tour.js"> i index.html för att plocka bort den.
// Resan: in genom stjärnmolnet till nära ytterkanten -> ut till översikt -> genom solen -> vidare ut
// till en stjärnhop -> ett varv runt hopen. Klick i vyn, Esc eller knappen avbryter.
// Välj annan slutgrupp med ?group=N i adressen.
import * as THREE from "three";

const wait = () => new Promise(r => { const t = setInterval(() => window.gaia && (clearInterval(t), r()), 100); });
await wait();
const { camera, controls, world, data, uniforms } = window.gaia;

// ---- Välj hop att avsluta vid: ?group=N, annars den grupp som ligger närmast Plejaderna, annars största ----
const PLEIADES = new THREE.Vector3(-121, 29, -54);
function pickGroup() {
  const q = new URLSearchParams(location.search).get("group");
  if (q !== null && data.groups[+q]) return +q;
  let best = 0, bestD = Infinity;
  data.groups.forEach((g, i) => {
    const d = new THREE.Vector3(...g.center).distanceTo(PLEIADES);
    if (d < bestD) { bestD = d; best = i; }
  });
  return bestD < 20 ? best : 0;
}

// Gaia-koordinater (pc) -> scenens koordinater
const toScene = v => world.localToWorld(v.clone());
const V = (x, y, z) => new THREE.Vector3(x, y, z);

function buildPath() {
  world.updateMatrixWorld();
  const gi = pickGroup();
  const G = V(...data.groups[gi].center);
  const u = G.clone().normalize();                                   // riktning sol -> hop
  const up = V(0, 0, 1);                                             // galaktiska nordpolen
  const side = new THREE.Vector3().crossVectors(u, up).normalize();  // vinkelrätt, i galaxplanet
  const R = 22, H = 6;                                               // banradie och höjd runt hopen

  const startPos = world.worldToLocal(camera.position.clone());
  const startTgt = world.worldToLocal(controls.target.clone());
  const O = V(0, 0, 0);
  // [kamerapunkt, blickpunkt, sekunder för att nå hit]
  const keys = [
    [startPos, startTgt, 0],
    [side.clone().multiplyScalar(300).add(V(0, 0, 60)), O, 4],                   // utanför molnet
    [side.clone().multiplyScalar(60).add(V(0, 0, 10)), side.clone().multiplyScalar(-300), 7],   // in bland stjärnorna
    [side.clone().multiplyScalar(-118).add(V(0, 0, 4)), side.clone().multiplyScalar(-400), 7],  // nära ytterkanten
    [u.clone().multiplyScalar(-260).add(V(0, 0, 150)), O, 6],                    // zooma ut, översikt
    [u.clone().multiplyScalar(-50).add(V(0, 0, 6)), O, 5],                       // sikta på solen
    [V(0, 0, 1.5), G, 3],                                                        // genom solen
    [G.clone().addScaledVector(u, -R).add(V(0, 0, H)), G, 7],                    // fram till hopen
  ];
  return { gi, G, u, R, H, keys };
}

const ease = f => 0.5 * f + 0.5 * f * f * (3 - 2 * f);   // halvvägs mellan linjär och smoothstep
const smooth = f => f * f * (3 - 2 * f);

let tour = null;
const btn = document.createElement("button");
btn.textContent = "🚀 Resa";
btn.title = "Kameraresa genom datan (klick i vyn avbryter)";
document.querySelector("#play").parentElement.appendChild(btn);

function start() {
  const p = buildPath();
  const pts = p.keys.map(k => toScene(k[0]));
  const curve = new THREE.CatmullRomCurve3(pts, false, "centripetal");
  const ends = []; let acc = 0;
  for (const k of p.keys) { acc += k[2]; ends.push(acc); }
  tour = { ...p, curve, ends, t: 0, orbitDur: 22, prevFocus: uniforms.uFocus.value };
  controls.enabled = false;
  btn.textContent = "⏹ Avbryt resa";
  // Dölj panelerna under resan, men behåll avbryt-knappen synlig
  for (const id of ["ui", "info", "hint"]) document.getElementById(id).style.visibility = "hidden";
  btn.style.cssText = "visibility:visible;position:fixed;top:12px;left:12px;z-index:10";
}

function stop() {
  if (!tour) return;
  uniforms.uFocus.value = tour.prevFocus;
  controls.target.copy(toScene(tour.G));
  controls.enabled = true;
  tour = null;
  for (const id of ["ui", "info", "hint"]) document.getElementById(id).style.visibility = "";
  btn.style.cssText = "";
  btn.textContent = "🚀 Resa";
}

btn.onclick = () => (tour ? stop() : start());
document.querySelector("canvas").addEventListener("pointerdown", stop);
addEventListener("keydown", e => e.key === "Escape" && stop());

const tmp = new THREE.Vector3();
window.gaia.onFrame.push(dt => {
  if (!tour) return;
  tour.t += dt;
  const { keys, ends, curve } = tour;
  const n = keys.length - 1;
  const pathEnd = ends[ends.length - 1];

  if (tour.t < pathEnd) {
    let i = 1;
    while (tour.t > ends[i]) i++;
    const f = (tour.t - ends[i - 1]) / (ends[i] - ends[i - 1]);
    camera.position.copy(curve.getPoint((i - 1 + ease(f)) / n));
    tmp.lerpVectors(toScene(keys[i - 1][1]), toScene(keys[i][1]), smooth(f));
  } else {
    // Ett varv runt hopen, med gruppen i fokus
    uniforms.uFocus.value = tour.gi;
    const f = Math.min((tour.t - pathEnd) / tour.orbitDur, 1);
    const a0 = Math.atan2(-tour.u.y, -tour.u.x);
    const a = a0 + smooth(f) * Math.PI * 2;
    const p = tour.G.clone().add(V(Math.cos(a) * tour.R, Math.sin(a) * tour.R, tour.H + Math.sin(a * 2) * 3));
    camera.position.copy(toScene(p));
    tmp.copy(toScene(tour.G));
    if (f >= 1) { tour.prevFocus = tour.gi; stop(); return; }   // stanna kvar med hopen i fokus
  }
  controls.target.copy(tmp);
  camera.lookAt(tmp);
});
