// Degree Navigator front end. The rules engine is the Python package in /py, run with Pyodide.
// Flow: 1 program -> 2 stream/options -> 3 courses (read from files, checked by the student) -> 4 results.
"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NOCACHE = { cache: "no-cache" };
const PILL = { met: "Complete", in_progress: "In progress", missing: "Still needed", manual: "Ask an advisor", info: "Note",
  unknown: "Needs your grades", not_checked: "Not checked" };
// What a course's result means for the degree. Letter grades are optional: they're only used to estimate the
// grade point average that graduation and "stay in Honours" rules ask for.
const STATUSES = [["passed", "Passed"], ["in_progress", "In progress"], ["failed", "Failed"], ["withdrawn", "Withdrawn"],
  ["no_credit", "No credit (NCR)"], ["transfer", "Transfer credit"]];
const LETTERS = ["A+", "A", "B+", "B", "C+", "C", "D+", "D", "E", "F"];
const STATUS = { "A+": "passed", A: "passed", "B+": "passed", B: "passed", "C+": "passed", C: "passed", "D+": "passed", D: "passed",
  P: "passed", TR: "passed", CR: "passed", E: "failed", F: "failed", IP: "in_progress", "": "in_progress", W: "withdrawn", NCR: "no_credit" };
const SAMPLE = `FW23 SC MATH 1013 3.00 A Applied Calculus I A
FW23 SC MATH 1014 3.00 A Applied Calculus II B+
FW23 SC MATH 1019 3.00 A Discrete Mathematics B
FW23 SC MATH 1025 3.00 A Applied Linear Algebra A
FW23 SC MATH 1130 3.00 A Introduction to Data Science A
FW23 SC MATH 1131 3.00 A Introduction to Statistics I B+
FW23 LE EECS 1015 3.00 A Intro. to Computer Science A
FW23 HH PSYC 1010 6.00 A Introduction to Psychology B
FW23 AP HIST 1010 6.00 A Making History B
SU24 SC BIOL 1000 3.00 A Biology I B
SU24 SC CHEM 1000 3.00 A Chemical Structure C+
FW24 SC MATH 2015 3.00 A Applied Multivariate Calculus B
FW24 SC MATH 2030 3.00 A Elementary Probability B
FW24 SC MATH 2130 3.00 A Principles of Data Science A
FW24 SC MATH 2131 3.00 A Introduction to Statistics II B+
FW24 LE EECS 1516 3.00 A Object Oriented Design B
FW24 LE EECS 2502 3.00 A Data Structures for Data Science B
FW24 AP ITEC 2620 3.00 A Introduction to Data Structures B
FW24 AP WRIT 2202 3.00 A Communication in Data Science B+
FW25 SC MATH 2022 3.00 A Linear Algebra II B
FW25 SC MATH 3171 3.00 A Linear Optimization A
FW25 SC MATH 3330 3.00 A Regression Analysis A
FW25 SC MATH 3333 3.00 A Data Analytics A
FW25 AP ITEC 3221 3.00 A Data and Information Management A
FW25 AP ITEC 3310 3.00 A Data Visualization A
FW26 SC MATH 3172 3.00 A Combinatorial Optimization in progress
FW26 SC MATH 4036 3.00 A Statistical Machine Learning in progress
FW26 SC MATH 4949 6.00 A Data Science Capstone in progress`;

let INDEX = null, py = null, api = null, loadedYear = null, lastAudit = null, chatMsgs = [], PROGS = [], chunksFor = null;
let OPTS = [], CHOSEN = [], SUGGEST = [], COURSES = [], STEP = 1;
let readyResolve;
const READY = new Promise((r) => { readyResolve = r; });
const yearData = {};

// ---------------------------------------------------------------- loading
function progress(pct, text) {
  $("loadfill").style.width = pct + "%";
  $("loadstatus").textContent = text;
  if (pct >= 100) setTimeout(() => $("loading").classList.add("hidden"), 1200);
  else $("loading").classList.remove("hidden");
}

function fetchYear(slug) {
  if (!yearData[slug]) {
    const base = `data/${slug}/`;
    // chunks.json (calendar text, ~2 MB) is only for the optional AI chat: fetched when the chat is first used
    yearData[slug] = Promise.all(["courses.json", "programs.json"].map((f) => fetch(base + f, NOCACHE).then((r) => {
      if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`);
      return r.text();
    })));
    yearData[slug].catch(() => { delete yearData[slug]; });   // a failed download can be retried
  }
  return yearData[slug];
}

async function boot() {
  progress(5, "Loading the list of programs…");
  try {
    INDEX = await (await fetch("data/index.json", NOCACHE)).json();
  } catch (e) { progress(5, "Could not load the calendar data. Please refresh the page."); return; }
  const years = INDEX.years.map((y) => y.year);
  $("year").innerHTML = years.map((y) => `<option>${esc(y)}</option>`).join("");
  $("year").value = years.includes("FW23/24") ? "FW23/24" : years[years.length - 1];
  setYearPrograms();
  showCoverage();
  fetchYear(yearInfo().slug);
  progress(15, "Starting the checker (usually 5–15 seconds on a first visit; pick your program meanwhile)…");
  try {
    py = await loadPyodide();
    progress(55, "Loading the rules engine…");
    const files = await (await fetch("py/manifest.json", NOCACHE)).json();
    py.FS.mkdirTree("/home/pyodide/ydn");
    const texts = await Promise.all(files.map((f) => fetch(`py/ydn/${f}`, NOCACHE).then((r) => r.text())));
    files.forEach((f, i) => py.FS.writeFile(`/home/pyodide/ydn/${f}`, texts[i]));
    py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
    api = py.pyimport("ydn.webapi");
  } catch (e) { progress(15, "Could not start the checker: " + e + ". Try refreshing, or a different browser."); return; }
  await prepareYear();
}

async function prepareYear() {
  if (!api) return;
  const y = yearInfo();
  if (loadedYear === y.year) return;
  const own = y.courses - (y.from_other_years || 0);
  progress(75, `Loading the ${y.year} calendar (${own.toLocaleString()} courses)…`);
  try {
    const [courses, programs] = await fetchYear(y.slug);
    const rules = await fetch("data/rules.json", NOCACHE).then((r) => { if (!r.ok) throw new Error(`rules.json: HTTP ${r.status}`); return r.text(); });
    api.load_year(y.year, courses, programs, rules, "[]");
  } catch (e) {
    progress(75, `Could not load the ${y.year} calendar (${e.message || e}). Check your connection and pick the year again, or refresh the page.`);
    return;
  }
  chunksFor = null;
  loadedYear = y.year;
  progress(100, `Ready: ${y.year} calendar loaded.`);
  readyResolve();
  if (COURSES.length) previewText(transcriptText());
}

async function engine() {
  if (api && loadedYear === $("year").value) return;
  progress(80, "Getting the checker ready…");
  await READY;
  if (loadedYear !== $("year").value) await prepareYear();
}

function yearInfo() { return INDEX.years.find((y) => y.year === $("year").value); }

function showCoverage() {
  const cov = INDEX.coverage[$("year").value];
  if (cov) $("coverage").textContent = `For the ${cov.year} calendar, ${cov.checkable_pct}% of ${cov.rules.toLocaleString()} program rules (including binding calendar notes) are checked automatically; the rest are listed as "ask an advisor" or "not checked", never silently skipped. Checked automatically is not the same as checked correctly: confirm with your advisor. Data updated ${INDEX.generated}.`;
}

// ---------------------------------------------------------------- steps
function go(step) {
  STEP = step;
  $("s1").classList.toggle("hidden", step !== 1);
  $("s2").classList.toggle("hidden", step !== 2);
  $("s3").classList.toggle("hidden", step !== 3);
  $("results").classList.toggle("hidden", step !== 4);
  for (const id of ["planner", "whatif", "countcheck", "chat", "advisor"]) $(id).classList.toggle("hidden", step !== 4);
  if (step !== 4) $("finder").classList.add("hidden");
  document.querySelectorAll(".stepper li").forEach((li) => {
    const n = +li.dataset.step;
    li.classList.toggle("on", n === step);
    li.classList.toggle("done", n < step);
    const b = li.querySelector("button");
    if (b) { if (n === step) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current"); }
  });
  window.scrollTo({ top: 0, behavior: "smooth" });
  const h = document.querySelector(step === 4 ? "#summary" : `#s${step} h2`);
  if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
}

// ---------------------------------------------------------------- 1. program picker
function parseTitle(p) {
  const parts = p.title.split(/\s+-\s*|\s*-\s+/).map((s) => s.trim()).filter(Boolean);
  let degree = (parts[1] || "").replace(/^Bachelors of/, "Bachelor of").trim();
  let type = parts.slice(2).join(" ").replace(/^90 credits$/i, "90 Credits").replace(/\s+/g, " ").trim();
  if (parts.length === 1) { degree = "Certificates and other programs"; type = "—"; }
  if (!type) type = "Standard";
  const fac = (p.code || "").split("-")[0];
  const facName = (p.faculty || fac || "Other").replace(/\s*\([A-Z]{2}\)\s*$/, "");
  return { ...p, name: parts[0], degree, type, fac, facName };
}

function setYearPrograms() {
  PROGS = yearInfo().programs.map(parseTitle);
  const counts = {};
  PROGS.forEach((p) => { counts[p.degree] = (counts[p.degree] || 0) + 1; });
  const first = ["Bachelor of Science", "Bachelor of Arts"];
  const rank = (d) => (first.indexOf(d) + 1) || (d.startsWith("Certificates") ? 999 : 99);
  const degrees = Object.keys(counts).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  const prev = $("degree").value;
  $("degree").innerHTML = degrees.map((d) => `<option>${esc(d)}</option>`).join("");
  $("degree").value = degrees.includes(prev) ? prev : degrees[0];
  fillFaculties();
}

function fillFaculties() {
  const facs = [...new Set(PROGS.filter((p) => p.degree === $("degree").value).map((p) => p.facName))].sort((a, b) => a.localeCompare(b));
  const prev = $("faculty").value;
  $("faculty").innerHTML = (facs.length > 1 ? `<option value="">All faculties</option>` : "") + facs.map((f) => `<option>${esc(f)}</option>`).join("");
  if (facs.includes(prev) || (prev === "" && facs.length > 1)) $("faculty").value = prev;
  fillNames();
}

function progsInScope() {
  const f = $("faculty").value;
  return PROGS.filter((p) => p.degree === $("degree").value && (!f || p.facName === f));
}

function fillNames() {
  const names = [...new Set(progsInScope().map((p) => p.name))].sort((a, b) => a.localeCompare(b));
  const prev = $("progname").value;
  $("progname").innerHTML = names.map((n) => `<option>${esc(n)}</option>`).join("");
  if (names.includes(prev)) $("progname").value = prev;
  fillTypes();
}

function fillTypes() {
  const opts = progsInScope().filter((p) => p.name === $("progname").value);
  const order = ["Honours", "Specialized Honours", "Honours Major/Minor", "Honours Double Major", "90 Credits", "Standard"];
  opts.sort((a, b) => ((order.indexOf(a.type) + 99) % 99) - ((order.indexOf(b.type) + 99) % 99) || a.type.localeCompare(b.type));
  const seen = {};
  opts.forEach((p) => { seen[p.type] = (seen[p.type] || 0) + 1; });
  const prev = $("progtype").value;
  $("progtype").innerHTML = opts.map((p) => `<option value="${esc(p.pid)}">${esc(p.type)}${seen[p.type] > 1 ? ` (${esc(p.code || p.fac)})` : ""}</option>`).join("");
  if (opts.some((p) => p.pid === prev)) $("progtype").value = prev;
  showChosen();
}

function currentProgram() { return PROGS.find((p) => p.pid === $("progtype").value); }

function showChosen() {
  const p = currentProgram();
  $("chosen").innerHTML = p ? `${esc(p.title)} <span class="status">· ${esc(p.faculty || "")} · ${esc($("year").value)} calendar</span>` : "";
  delete $("major").dataset.user;
  OPTS = []; CHOSEN = [];
}

function selectProgram(pid) {
  const p = PROGS.find((x) => x.pid === pid);
  if (!p) return;
  $("degree").value = p.degree; fillFaculties();
  $("faculty").value = [...$("faculty").options].some((o) => o.value === p.facName) ? p.facName : ""; fillNames();
  $("progname").value = p.name; fillTypes();
  $("progtype").value = p.pid; showChosen();
  $("searchhits").innerHTML = "";
  $("progsearch").value = "";
}

function rankPrograms(text) {
  const q = text.toLowerCase().split(/\s+/).filter(Boolean)
    .map((w) => ({ bsc: "science", ba: "arts", hons: "honours" }[w] || w));
  if (!q.length) return null;
  const all = PROGS.filter((p) => q.every((w) => `${p.title} ${p.facName}`.toLowerCase().includes(w)));
  // rank: the program name itself first ("psychology" -> Psychology, not Psychology (Bilingual)), then names that
  // start with the words, then the rest; variants in brackets and certificates last unless asked for
  const phrase = q.join(" ");
  const score = (p) => {
    const name = p.name.toLowerCase().replace(/\s+/g, " ");
    let s = 0;
    if (name === phrase || q.every((w) => name.split(/[\s()&,-]+/).includes(w)) && !/\(/.test(name)) s += 100;
    if (name.startsWith(q[0])) s += 30;
    if (/\(/.test(name) && !q.some((w) => name.includes("(" + w) || /bilingual|trilingual|stream/.test(w))) s -= 20;
    if (/certificate|international|dual/i.test(p.title) && !q.some((w) => /certif|internat|dual/.test(w))) s -= 15;
    if (p.type === "Honours" || p.type === "Specialized Honours") s += 5;
    return s;
  };
  return all.map((p) => [score(p), p]).sort((a, b) => b[0] - a[0] || a[1].title.localeCompare(b[1].title)).map((x) => x[1]);
}

function searchPrograms() {
  const hits = rankPrograms($("progsearch").value);
  if (!hits) { $("searchhits").innerHTML = ""; return; }
  const shown = hits.slice(0, 20);
  $("searchhits").innerHTML = shown.length ? shown.map((p) => `<button class="hit" data-pid="${esc(p.pid)}">${esc(p.title)} <span class="fac">${esc(p.facName)}</span></button>`).join("") +
      (hits.length > shown.length ? `<span class="hint">${hits.length - shown.length} more: add a word (e.g. "honours", "BSc", a faculty) or use the lists below.</span>` : "")
    : `<span class="hint">No program matches. Try fewer words.</span>`;
  $("searchhits").setAttribute("aria-label", `${hits.length} program${hits.length === 1 ? "" : "s"} found`);
}

// ---------------------------------------------------------------- 2. stream / options
async function toOptions() {
  const p = currentProgram();
  if (!p) return;
  $("to2").disabled = true;
  $("to2").textContent = "One moment…";
  await engine();
  $("to2").disabled = false;
  $("to2").textContent = "Next: stream / options";
  OPTS = JSON.parse(api.options(p.pid));
  if (CHOSEN.length !== OPTS.length) CHOSEN = OPTS.map(() => "auto");
  renderOptions();
  go(2);
}

function renderOptions() {
  const p = currentProgram();
  if (!OPTS.length) {
    $("optbox").innerHTML = `<p class="okbox"><b>${esc(p.title)}</b> has no streams or options to choose. Go straight to your courses.</p>`;
    return;
  }
  $("optbox").innerHTML = `<p class="hint">Your program asks you to choose. Pick yours first so your courses are checked against the right list.
      If you're not sure, leave <b>Suggest from my courses</b> and we'll match it to what you've taken.</p>` +
    OPTS.map((g, gi) => `<div class="optgroup"><h3>${esc(g.section || g.title)} <span class="status">· choose ${g.choose === "1" ? "one" : esc(g.choose)}</span></h3>
      <label class="opt ${CHOSEN[gi] === "auto" ? "picked" : ""}"><input type="radio" name="opt${gi}" value="auto" ${CHOSEN[gi] === "auto" ? "checked" : ""}>
        <span>Not sure: suggest from my courses</span></label>
      ${g.options.map((o) => `<label class="opt ${CHOSEN[gi] === o.label ? "picked" : ""}"><input type="radio" name="opt${gi}" value="${esc(o.label)}" ${CHOSEN[gi] === o.label ? "checked" : ""}>
        <span><b>${esc(o.label)}</b></span>
        <span class="oc">${o.courses.map((c) => esc(c.course.replace(/^[A-Z]{2}\//, ""))).join(" · ")}</span></label>`).join("")}</div>`).join("");
  $("optbox").querySelectorAll("input[type=radio]").forEach((r) => {
    r.onchange = () => {
      const gi = +r.name.slice(3);
      CHOSEN[gi] = r.value;
      renderOptions();
    };
  });
}

// ---------------------------------------------------------------- 3. courses
async function readFiles(files) {
  files = [...files].filter(Boolean);
  if (!files.length) return;
  $("reading").classList.remove("hidden");
  const setStatus = (t) => { $("readstatus").textContent = t; };
  const setPct = (p) => { $("readfill").style.width = Math.round(5 + 95 * p) + "%"; };
  const texts = [];
  for (const [i, f] of files.entries()) {
    setStatus(`Reading ${f.name || "pasted image"} (${i + 1} of ${files.length})…`);
    setPct(i / files.length);
    try {
      texts.push(await OCR.readFile(f, setStatus, (p) => setPct((i + p) / files.length)));
    } catch (e) {
      setStatus(`Couldn't read ${f.name || "the image"}: ${e.message}. Try a PNG/JPG screenshot or paste the text.`);
      return;
    }
  }
  setPct(1);
  const text = texts.join("\n");
  $("transcript").value = text;
  await engine();
  previewText(text);
  setStatus(`Read ${files.length} file${files.length === 1 ? "" : "s"}. Check the list below.`);
}

function previewText(text) {
  if (!api || !text.trim()) { COURSES = []; renderRead(); return; }
  COURSES = JSON.parse(api.preview(text)).courses.map((c) => ({ ...c, keep: true }));
  renderRead();
  suggest();
}

function isTransfer(c) { return c.source === "transfer" || c.grade === "TR" || /\dXXX$/.test(c.course); }

function gradeToken(c) {
  if (isTransfer(c) && c.status === "passed") return "TR";
  const letter = LETTERS.includes(c.grade) ? c.grade : "";
  if (c.status === "passed") return letter && !["E", "F"].includes(letter) ? letter : "P";
  if (c.status === "failed") return letter === "E" ? "E" : "F";
  return { in_progress: "IP", withdrawn: "W", no_credit: "NCR" }[c.status] || "IP";
}

function transcriptText() {
  return COURSES.filter((c) => c.keep).map((c) => {
    const term = isTransfer(c) ? "Transfer credit" : /^(FW|SU) \d{4}/.test(c.term || "") ? c.term.slice(0, 7) : "";
    return `${term} ${c.course.replace("/", " ")} ${Number(c.credits).toFixed(2)} ${gradeToken(c)}`.trim();
  }).join("\n");
}

function renderRead() {
  const box = $("readcheck");
  if (!COURSES.length) { box.classList.add("hidden"); $("readcount").textContent = ""; return; }
  box.classList.remove("hidden");
  const kept = COURSES.filter((c) => c.keep);
  const missing = kept.filter((c) => c.grade_missing && c.status === "in_progress");
  const unknown = kept.filter((c) => !c.in_calendar && !isTransfer(c));
  const transfer = kept.filter((c) => isTransfer(c) && c.status === "passed");
  const credits = kept.filter((c) => c.status === "passed").reduce((s, c) => s + Number(c.credits), 0);
  const ip = kept.filter((c) => c.status === "in_progress").reduce((s, c) => s + Number(c.credits), 0);
  const statusOf = (c) => (isTransfer(c) && c.status === "passed" ? "transfer" : c.status);
  box.innerHTML = `<div class="readhead"><h3>Check what we read: ${kept.length} course${kept.length === 1 ? "" : "s"}</h3>
      <span class="status">${credits} credits passed${ip ? ` · ${ip} in progress` : ""}${transfer.length ? ` · ${transfer.reduce((s, c) => s + Number(c.credits), 0)} transfer` : ""}</span></div>
    ${missing.length ? `<div class="warnbox">${missing.length} course${missing.length === 1 ? " has" : "s have"} no result on the file. They're treated as <b>in progress</b>; change the status if that's wrong.</div>` : ""}
    ${unknown.length ? `<div class="warnbox">${unknown.length} code${unknown.length === 1 ? " isn't" : "s aren't"} in this calendar year (${esc(unknown.map((c) => c.course).join(", "))}). It may be an older course, or a misread code: fix it or remove it.</div>` : ""}
    ${transfer.length ? `<div class="okbox">${transfer.length} transfer credit${transfer.length === 1 ? "" : "s"} (${esc(transfer.map((c) => c.course).join(", "))}). They count toward your total and toward rules that accept that subject and level; the residency rule (credits that must be taken at York) is checked in your results.</div>` : ""}
    ${!missing.length && !unknown.length && !transfer.length ? `<div class="okbox">Everything was read. Repeated courses are already resolved: only the latest attempt counts, and withdrawn / NCR attempts are set aside.</div>` : ""}
    <div class="tablewrap"><table class="read"><caption class="sr">Courses read from your file. Change a status or credits, or remove a course.</caption>
    <thead><tr><th scope="col">Course</th><th scope="col">Title</th><th scope="col">Credits</th><th scope="col">Session</th><th scope="col">Result</th><th scope="col">Grade <span class="hint">(optional, for GPA)</span></th><th scope="col"><span class="sr">Remove</span></th></tr></thead><tbody>
    ${COURSES.map((c, i) => `<tr class="${!c.keep ? "gone" : (c.grade_missing && c.status === "in_progress") || (!c.in_calendar && !isTransfer(c)) ? "flag" : ""}">
      <th scope="row">${esc(c.course)}</th><td>${esc(c.title || (isTransfer(c) ? "Transfer credit" : "—"))}</td>
      <td><input data-i="${i}" data-f="credits" value="${Number(c.credits).toFixed(2)}" size="4" inputmode="decimal" aria-label="Credits for ${esc(c.course)}"></td>
      <td>${esc(isTransfer(c) ? "Transfer" : c.term || "")}</td>
      <td><select data-i="${i}" data-f="status" aria-label="Result for ${esc(c.course)}">${STATUSES.map(([v, t]) => `<option value="${v}" ${statusOf(c) === v ? "selected" : ""}>${t}</option>`).join("")}</select></td>
      <td>${isTransfer(c) ? "" : `<select data-i="${i}" data-f="grade" aria-label="Letter grade for ${esc(c.course)} (optional)"><option value="">—</option>${LETTERS.map((g) => `<option ${c.grade === g ? "selected" : ""}>${g}</option>`).join("")}</select>`}</td>
      <td><button class="small ghost" data-i="${i}" data-f="keep" aria-label="${c.keep ? "Remove" : "Put back"} ${esc(c.course)}">${c.keep ? "Remove" : "Undo"}</button></td></tr>`).join("")}
    </tbody></table></div>
    <div class="row"><label class="inline">Add a course <input id="addcode" placeholder="e.g. SC MATH 2565 3.00 B+"></label><button class="small" id="addbtn">Add</button></div>`;
  box.querySelectorAll("[data-f]").forEach((el) => {
    const i = +el.dataset.i, f = el.dataset.f;
    if (f === "keep") el.onclick = () => { COURSES[i].keep = !COURSES[i].keep; renderRead(); };
    else el.onchange = () => {
      const c = COURSES[i];
      if (f === "status") {
        c.source = el.value === "transfer" ? "transfer" : (c.source === "transfer" && !/\dXXX$/.test(c.course) ? "york" : c.source);
        c.status = el.value === "transfer" ? "passed" : el.value;
        if (el.value === "transfer") c.grade = "TR"; else if (c.grade === "TR") c.grade = "";
        if (c.status === "failed" && !["E", "F"].includes(c.grade)) c.grade = "F";
        if (c.status === "passed" && ["E", "F"].includes(c.grade)) c.grade = "";
        c.grade_missing = false;
      }
      if (f === "grade") {
        c.grade = el.value;
        if (["E", "F"].includes(el.value)) c.status = "failed";
        else if (el.value && ["failed", "in_progress"].includes(c.status)) c.status = "passed";
        c.grade_missing = false;
      }
      if (f === "credits") c.credits = parseFloat(el.value) || c.credits;
      renderRead();
    };
  });
  $("addbtn").onclick = () => {
    const extra = JSON.parse(api.preview($("addcode").value)).courses;
    if (!extra.length) { $("addcode").value = ""; $("addcode").placeholder = "Couldn't find a course code there. Try SC MATH 2565 3.00 B+"; return; }
    for (const c of extra) {
      const at = COURSES.findIndex((x) => x.course.split("/").pop() === c.course.split("/").pop());
      if (at >= 0) COURSES[at] = { ...c, keep: true }; else COURSES.push({ ...c, keep: true });
    }
    renderRead();
    suggest();
  };
  $("readcount").textContent = "";
  $("readlive").textContent = `${kept.length} courses read: ${credits} credits passed${ip ? `, ${ip} in progress` : ""}.`;
}

// ---------------------------------------------------------------- transfer credits (asked directly)
function addTransfer() {
  const subj = $("trsubj").value.trim().toUpperCase().replace(/[^A-Z/ ]/g, "");
  const lvl = $("trlevel").value;
  const num = $("trnum").value.trim().toUpperCase();
  const cr = parseFloat($("trcred").value);
  const msg = $("trmsg");
  if (!/^([A-Z]{2}\/)?[A-Z]{2,4}$/.test(subj.replace(/\s+/g, "")) || !(cr > 0 && cr <= 30)) {
    msg.textContent = "Enter a subject like ECON or AP/ECON and the credits (e.g. 6).";
    return;
  }
  const code = /^\d{4}$/.test(num) ? num : `${lvl}XXX`;
  const line = `Transfer credit ${subj.replace("/", " ")} ${code} ${cr.toFixed(2)} TR`;
  const got = api ? JSON.parse(api.preview(line)).courses : [];
  if (!got.length) { msg.textContent = `Couldn't read "${subj} ${code}". Check the subject code.`; return; }
  for (const c of got) COURSES.push({ ...c, source: "transfer", grade: "TR", status: "passed", keep: true });
  $("trsubj").value = ""; $("trnum").value = ""; $("trcred").value = "";
  msg.textContent = `Added ${got[0].course} (${cr} credits) as a transfer credit.`;
  renderRead();
  suggest();
}

function statusChip(s) {
  const m = { passed: ["done", "passed"], in_progress: ["in_progress", "in progress"], failed: ["grey", "failed: doesn't count"],
    withdrawn: ["grey", "withdrawn"], no_credit: ["grey", "NCR: doesn't count"], no_grade: ["in_progress", "no grade yet"], audit: ["grey", "audit"] };
  const [cls, t] = m[s] || ["grey", s];
  return `<span class="chip ${cls}">${t}</span>`;
}

function suggest() {
  const p = currentProgram();
  if (!p || !OPTS.length || !COURSES.length || !CHOSEN.includes("auto")) { $("suggestbox").classList.add("hidden"); SUGGEST = []; return; }
  SUGGEST = JSON.parse(api.suggest_options(p.pid, transcriptText()));
  const parts = OPTS.map((g, gi) => {
    if (CHOSEN[gi] !== "auto") return "";
    const s = SUGGEST[gi] || {};
    const best = (s.options || []).find((o) => o.label === s.suggested);
    return s.suggested
      ? `<p><b>${esc(g.section || g.title)}:</b> your courses point to <b>${esc(s.suggested)}</b>
          (${best.done.length} of its ${best.of} listed courses: ${esc(best.done.map((c) => c.replace(/^[A-Z]{2}\//, "")).join(", "))}).
          <button class="small" data-pick="${gi}" data-label="${esc(s.suggested)}">Use ${esc(s.suggested)}</button>
          <button class="small ghost" data-back="1">Pick a different one</button></p>`
      : `<p><b>${esc(g.section || g.title)}:</b> none of your courses match an option yet. <button class="small ghost" data-back="1">Pick one</button></p>`;
  }).join("");
  $("suggestbox").innerHTML = `<div class="warnbox">${parts}</div>`;
  $("suggestbox").classList.remove("hidden");
  $("suggestbox").querySelectorAll("[data-pick]").forEach((b) => { b.onclick = () => { CHOSEN[+b.dataset.pick] = b.dataset.label; suggest(); $("readcount").textContent = `Using ${b.dataset.label}.`; }; });
  $("suggestbox").querySelectorAll("[data-back]").forEach((b) => { b.onclick = () => { renderOptions(); go(2); }; });
}

function chosenLabels() {
  return OPTS.map((g, gi) => (CHOSEN[gi] === "auto" ? (SUGGEST[gi] || {}).suggested || "" : CHOSEN[gi])).filter(Boolean);
}

// ---------------------------------------------------------------- 4. the check
async function runAudit() {
  if (!COURSES.length && $("transcript").value.trim()) { await engine(); previewText($("transcript").value); }
  if (!COURSES.filter((c) => c.keep).length) { $("readcount").textContent = "Add your courses first (upload a file, paste a screenshot or type them)."; return; }
  await engine();
  const p = currentProgram();
  if (!p) { go(1); return; }
  const text = transcriptText();
  const out = JSON.parse(api.audit(p.pid, text, $("major").dataset.user ? $("major").value : "", chosenLabels().join("|")));
  out.courses.forEach((c) => {           // keep the student's own choices (transfer) in the results view
    const mine = COURSES.find((x) => x.keep && x.course.split("/").pop() === c.course.split("/").pop());
    if (mine && isTransfer(mine)) c.source = "transfer";
  });
  lastAudit = out;
  if (!$("major").dataset.user) $("major").value = out.major_subjects.join(", ");
  go(4);
  render(out);
  $("summarytext").value = api.advisor_summary();
}

function leaves(v, acc = []) {
  if (v.status === "not_chosen") return acc;
  if (v.kind === "group") (v.children || []).forEach((c) => leaves(c, acc));
  else acc.push(v);
  return acc;
}

function render(out) {
  const all = out.sections.flatMap((s) => leaves(s));
  const reqs = all.filter((l) => !["total", "upper_level"].includes(l.kind) && l.status !== "info");
  const n = (s) => reqs.filter((l) => l.status === s).length;
  const total = all.find((l) => l.kind === "total" && /of [\d.]+ credits done/.test(l.message || ""));
  const upper = all.find((l) => l.kind === "upper_level");
  let done = 0, ip = 0, need = 120;
  if (total) {
    const m = /([\d.]+) of ([\d.]+) credits done(?:, ([\d.]+) in progress)?/.exec(total.message || "");
    if (m) { done = +m[1]; need = +m[2]; ip = +(m[3] || 0); }
  } else if (out.credits) {
    // no "overall total" rule in this program: the engine counts the credits and takes the target from the section totals
    done = out.credits.done; ip = out.credits.in_progress; need = out.credits.need || need;
  }
  const pct = (x) => Math.min(100, (100 * x) / (need || 1));
  const missing = reqs.filter((l) => l.status === "missing");
  if (upper && upper.status === "missing") missing.push({ ...upper, rule_text: "courses numbered 3000 or 4000 (any that fit your other requirements count too)" });
  const manual = reqs.filter((l) => l.status === "manual");
  const checks = out.degree_checks || [];
  const cn = (s) => checks.filter((c) => c.status === s).length;
  const used = chosenLabels();
  $("summary").innerHTML = `<div class="prog">${esc(out.program)} <span class="status">· ${esc(out.year)} calendar${used.length ? ` · ${esc(used.join(", "))}` : ""} · ${out.courses_read} courses</span></div>
    <div class="stat ${done >= need ? "good" : "mid"}"><div class="v">${done}<span class="status"> / ${need}</span></div><div class="l">credits done${ip ? ` (+${ip} in progress)` : ""}</div></div>
    <div class="stat ${Math.max(0, need - done - ip) ? "bad" : "good"}"><div class="v">${Math.max(0, need - done - ip)}</div><div class="l">credits still to take after this term</div></div>
    <div class="stat good"><div class="v">${n("met")}<span class="status"> / ${reqs.length}</span></div><div class="l">requirements complete${n("in_progress") ? ` · ${n("in_progress")} finishing this term` : ""}</div></div>
    <div class="stat ${missing.length ? "bad" : "good"}"><div class="v">${missing.length}</div><div class="l">still to do${manual.length ? ` · ${manual.length} to ask an advisor` : ""}</div></div>
    ${total ? `<div class="bar"><span class="b-done" style="width:${pct(done)}%"></span><span class="b-ip" style="width:${pct(ip)}%"></span></div>
    <div class="legend">Green: credits passed. Amber: in progress.${upper ? ` Upper-level (3000/4000) credits: ${esc((upper.message || "").replace(/ credits done/, ""))}.` : ""}</div>` : ""}
    ${checks.length ? `<div class="legend rulesline">Graduation rules: ${cn("met")} met${cn("missing") + cn("in_progress") ? ` · <b>${cn("missing") + cn("in_progress")} not met yet</b>` : ""}${cn("unknown") ? ` · ${cn("unknown")} need your grades` : ""}${cn("not_checked") ? ` · ${cn("not_checked")} not checked by this tool` : ""}. <a href="#rules">See them</a>.</div>` : ""}`;
  renderRules(checks);

  // still to do (red)
  const what = (l) => {
    const miss = (l.items || []).filter((i) => i.state === "missing");
    if (l.kind === "credits_from" && (l.items || []).length <= 3 && miss.length === l.items.length)
      return `Take ${miss.length > 1 ? "one of: " : ""}${miss.map((i) => `<b>${esc(i.course)}</b>${i.title ? ` ${esc(i.title)}` : ""}`).join(" or ")}`;
    if (l.kind === "all_of" && miss.length) {
      const got = (l.items || []).filter((i) => i.state !== "missing");
      return `Still to take: ${miss.map((i) => `<b>${esc(i.course)}</b>${i.title ? ` ${esc(i.title)}` : ""}`).join(", ")}` +
        (got.length ? `<div class="where" style="margin-top:6px">Already done in this group (${got.length} of ${l.items.length}):</div><div class="chips">${got.map(chip).join("")}</div>` : "");
    }
    if (l.need) return `<b>${l.need} more credits</b>${l.rule_text ? `: ${esc(l.rule_text)}` : ""}`;
    return esc(l.message || "");
  };
  const todo = $("todo");
  const ruleGaps = checks.filter((c) => ["missing", "in_progress", "unknown", "not_checked"].includes(c.status)).length;
  todo.classList.toggle("alldone", !missing.length && !manual.length);
  todo.innerHTML = (!missing.length && !manual.length)
    ? `<h2>✓ No course requirement missing</h2><p>Every course requirement the checker can read is done${n("in_progress") ? " or in progress" : ""}.${ruleGaps ? ` ${ruleGaps} graduation rule${ruleGaps === 1 ? " still needs" : "s still need"} attention below.` : ""} Confirm with your advisor before you apply to graduate.</p>`
    : `<h2>✗ Still to do (${missing.length})</h2><ul>${missing.map((l) => `<li class="req-like"><div class="where">${esc(l.section)}${titleOf(l) !== l.section ? ` › ${esc(titleOf(l))}` : ""}</div>${what(l)}
         ${(l.items || []).filter((i) => i.state === "missing").slice(0, 3).map((i) => `<div class="links">${esc(i.course)}: ${courseLinks(i.course, i.credits)}</div>`).join("")}
         ${["bucket", "credits_from"].includes(l.kind) && (l.kind === "bucket" || (l.items || []).length > 3) ? `<div><button class="small link" data-elig="${esc(l.rule_id)}">See every course that counts</button></div><div class="elig hidden"></div>` : ""}</li>`).join("")}
       ${manual.map((l) => `<li class="manual"><div class="where">${esc(l.section)} › ${esc(titleOf(l))}</div>Ask an advisor: ${esc((l.message || "").replace(/^Confirm with an advisor /, ""))}</li>`).join("")}</ul>`;

  // done (green)
  const doneReqs = reqs.filter((l) => l.status === "met" || l.status === "in_progress");
  $("done").innerHTML = `<h2>✓ Done (${n("met")})${n("in_progress") ? ` <span class="status">+ ${n("in_progress")} in progress</span>` : ""}</h2>
    <ul>${doneReqs.map((l) => {
      const courses = (l.items || []).filter((i) => i.state !== "missing").map(chip).join("") ||
        (l.used || []).map(usedChip).join("");
      if (!courses) return "";      // a list of options the student didn't need (another part of the rule was used)
      return `<li class="${l.status === "in_progress" ? "ip" : ""}"><div class="where">${esc(l.section)}${titleOf(l) !== l.section ? ` › ${esc(titleOf(l))}` : ""}</div><div class="chips">${courses}</div></li>`;
    }).join("")}</ul>`;

  $("sections").innerHTML = out.sections.map(sectionCard).join("");
  renderCategories();
  myCourses(out.courses);
  $("resultslive").textContent = `Results: ${done} of ${need} credits done, ${missing.length} course requirement${missing.length === 1 ? "" : "s"} still to do, ${checks.length} graduation rules listed.`;
}

function renderRules(checks) {
  const box = $("rules");
  if (!checks.length) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  const shown = checks.filter((c) => c.status !== "not_checked");
  const unchecked = checks.filter((c) => c.status === "not_checked");
  const row = (c) => `<li class="rule ${c.status}"><div class="req-head"><div class="req-title">${esc(c.title)}</div><span class="pill ${c.status}">${PILL[c.status] || c.status}</span></div>
      <div class="req-note">${esc(c.message)}</div>${c.source && c.source !== c.message ? `<details class="src"><summary>Calendar wording</summary><div class="where">${esc(c.source)}</div></details>` : ""}</li>`;
  box.innerHTML = `<h2>Graduation rules</h2>
    <p class="hint">Rules that apply to the whole degree rather than to one requirement: grade point average, credits that must be taken at York, upper-level credits and minimum grades. Averages are estimates from the grades you entered; your official GPA is on your York record.</p>
    <ul class="rules">${shown.map(row).join("")}</ul>
    ${unchecked.length ? `<details class="unchecked"><summary><b>${unchecked.length} rule${unchecked.length === 1 ? "" : "s"} this tool doesn't check</b>: ask an advisor about ${unchecked.length === 1 ? "it" : "these"}</summary><ul class="rules">${unchecked.map(row).join("")}</ul></details>` : ""}`;
}

function sectionCard(s) {
  const body = (s.children || []).map((c) => node(c, 0)).join("");
  if (!body.trim()) return "";           // notes only: nothing to check
  const st = s.status === "info" ? "met" : s.status;
  const tot = leaves(s).find((l) => l.kind === "total");
  const left = tot ? tot.need : s.need;
  return `<div class="section ${st}"><div class="sec-head"><h3>${esc(s.title)}</h3><span class="pill ${st}">${PILL[st] || st}${left && st !== "met" ? ` · ${left} cr left` : ""}</span></div>
    <div class="sec-body">${body}</div></div>`;
}

function node(v, depth) {
  if (v.status === "not_chosen") return "";
  if (v.kind === "group") {
    const kids = v.children || [];
    const repeats = kids.some((c) => c.title === v.title);
    let head = v.title && depth < 3 && !repeats ? `<div class="subhead">${esc(v.title)}</div>` : "";
    if (v.mode && v.mode !== "all") {
      const chosen = kids.filter((c) => c.status !== "not_chosen");
      const names = (v.options || []);
      head += names.length
        ? `<div class="choice">Choose ${v.mode === "1" ? "one" : v.mode} of: ${names.map((o) => (v.chosen || []).includes(o) ? `<b>${esc(o)}</b>` : esc(o)).join(" · ")}${(v.chosen || []).length ? ` <button class="small link" data-goto="2">change</button>` : ""}</div>`
        : `<div class="choice">Any one of these:</div>`;
      return head + (chosen.length ? chosen : kids).map((c) => node(c, depth + 1)).join("");
    }
    return head + kids.map((c) => node(c, depth + 1)).join("");
  }
  return leaf(v);
}

function chip(i) {
  const label = i.state === "done" ? "✓" : i.state === "in_progress" ? "◔" : "✗";
  const word = i.state === "done" ? "done" : i.state === "in_progress" ? "in progress" : "not done";
  const via = i.via ? ` <small>${i.via_kind === "substitute" ? "by" : "via"} ${esc(i.via)}</small>` : "";
  const tip = !i.via ? i.title
    : i.via_kind === "same" ? `${i.via} is cross-listed with ${i.course}`
    : i.via_kind === "substitute" ? `${i.via} together replace ${i.course} (the program's course substitutes table)`
    : `Counted as equivalent: ${i.via} is a course credit exclusion of ${i.course}. Confirm with an advisor.`;
  return `<span class="chip ${i.state}${i.via ? " equiv" : ""}" title="${esc(tip)}"><span aria-hidden="true">${label}</span><span class="sr">${word}:</span> ${esc(i.course)}${via}</span>`;
}

function usedChip(u) {
  const ok = u.status === "passed";
  return `<span class="chip ${ok ? "done" : "in_progress"}"><span aria-hidden="true">${ok ? "✓" : "◔"}</span><span class="sr">${ok ? "done" : "in progress"}:</span> ${esc(u.course)}</span>`;
}

function titleOf(l) {
  if (l.kind === "credits_from" && (l.items || []).length === 1) return "Required course";
  if (l.kind === "bucket" && l.title === "Credits") return /elective/i.test(l.rule_text || "") ? "Elective credits" : "Credits from approved courses";
  return l.title;
}

function leaf(l) {
  const st = l.status === "info" ? "met" : l.status;
  const title = titleOf(l);
  const used = (l.used || []).map(usedChip).join("");
  const browse = (l.kind === "bucket" && !["manual", "info"].includes(l.status)) || (l.kind === "credits_from" && (l.items || []).length > 4)
    ? `<button class="small" data-elig="${esc(l.rule_id)}">See every course that counts</button>` : "";
  const findBtn = browse + (["missing", "in_progress"].includes(st) && ["bucket", "credits_from"].includes(l.kind)
    ? ` <button class="small ghost" data-rule="${esc(l.rule_id)}" data-label="${esc(title)}">Suggest what I can take next</button>` : "");
  let inner = "";
  if (l.kind === "all_of") {
    inner = `<div class="chips">${(l.items || []).map(chip).join("")}</div>`;
  } else if (l.kind === "credits_from") {
    const took = (l.items || []).filter((i) => i.state !== "missing");
    const rest = (l.items || []).filter((i) => i.state === "missing");
    inner = `<div class="req-note">${l.credits} credits from ${l.items.length > 1 ? "these courses" : "this course"}</div>
      <div class="chips">${took.map(chip).join("")}${st !== "met" && rest.length <= 4 ? rest.map((i) => `<span class="chip ${st === "missing" ? "missing" : "option"}" title="${esc(i.title)}">${st === "missing" ? "✗" : ""} ${esc(i.course)}</span>`).join("") : ""}</div>
      ${rest.length > 4 || (st === "met" && rest.length) ? `<details class="opts"><summary>${st === "met" ? "Other options" : "Options"} (${rest.length})</summary><div class="chips">${rest.map((i) => `<span class="chip option" title="${esc(i.title)}">${esc(i.course)}${i.title ? ` <small>${esc(i.title)}</small>` : ""}</span>`).join("")}</div></details>` : ""}`;
  } else if (l.kind === "bucket" && l.status === "info") {
    inner = `<div class="req-note">${esc(l.message || "")}</div>`;
  } else if (l.kind === "bucket") {
    inner = `${l.rule_text ? `<div class="req-note">${esc(l.rule_text)}</div>` : ""}<div class="chips">${used || (st === "manual" ? "" : `<span class="chip grey">none yet</span>`)}</div>`;
  } else {
    inner = `<div class="req-note">${esc(l.message || "")}</div>`;
  }
  const needLine = st === "missing" && l.need ? `<div class="need">✗ ${l.need} more credit${l.need === 1 ? "" : "s"} needed</div>` : "";
  const why = ((l.message || "").match(/\(([^)]*)\)/) || [])[1] || "unclear wording";
  const askLine = st === "manual" ? `<div class="ask">The checker can't read this rule (${esc(why)}). Ask your advisor.</div>` : "";
  return `<div class="req"><div class="req-head"><div class="req-title">${esc(title)}</div><span class="pill ${st}">${PILL[st] || st}</span></div>
    ${inner}${needLine}${askLine}${findBtn ? `<div style="margin-top:8px">${findBtn}</div>` : ""}<div class="elig hidden"></div></div>`;
}

// ---------------------------------------------------------------- course links (timetable, Rate My Professors)
const RMP_YORK = 1495;
// York's timetable is per academic year (Fall/Winter starting in September, then the following Summer)
const NOW = new Date();
const TIMETABLE_AY = NOW.getMonth() >= 8 ? NOW.getFullYear() : NOW.getFullYear() - 1;
function courseLinks(course, credits) {
  const m = /^(?:([A-Z]{2})\/)?([A-Z]{2,4}) (\d{4})/.exec(course || "");
  if (!m) return "";
  const [, fac, sj, cn] = m;
  const cr = Number(credits || 3).toFixed(2);
  const tt = (ss) => `https://w2prod.sis.yorku.ca/Apps/WebObjects/cdm.woa/wa/crsq?fa=${fac || "SC"}&sj=${sj}&cn=${cn}&cr=${cr}&ay=${TIMETABLE_AY}&ss=${ss}`;
  return `<span class="links"><a href="${tt("FW")}" target="_blank" rel="noopener" title="Terms, sections and instructors on York's timetable">Fall/Winter timetable</a>
    <a href="${tt("SU")}" target="_blank" rel="noopener" title="Summer sections and instructors on York's timetable">Summer timetable</a>
    <a href="https://www.ratemyprofessors.com/search/professors/${RMP_YORK}?q=" target="_blank" rel="noopener" title="Opens a search of York instructors on Rate My Professors: find the instructor's name on the timetable first">Search Rate My Professors</a></span>`;
}

// ---------------------------------------------------------------- what counts where
function renderCategories() {
  const cats = JSON.parse(api.categories());
  const box = $("cats");
  if (!cats.length) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  const rows = cats.map((c) => {
    const st = c.status === "info" ? "met" : c.status;
    const label = c.title && !/^(credits?|requirement)$/i.test(c.title) ? c.title : "";
    const counts = c.counts ? `Counts: ${esc(c.counts)}` : `The checker can't read this rule (${esc(c.why_manual)}).`;
    return `<div class="req cat"><div class="req-head"><div><div class="req-title">${esc(c.section)}${label && label !== c.section ? ` › ${esc(label)}` : ""}</div>
        <div class="req-note">${counts}</div></div>
        <span class="pill ${st}">${PILL[st] || st}${c.need && st !== "met" ? ` · ${c.need} cr left` : ""}</span></div>
      <div class="chips">${c.used.map((u) => `<span class="chip done">✓ ${esc(u)}</span>`).join("") || (c.counts && st !== "met" ? `<span class="chip missing">✗ nothing counted yet</span>` : "")}</div>
      ${c.counts && c.status !== "info" ? `<div style="margin-top:8px"><button class="small" data-elig="${esc(c.rule_id)}">See every course that counts</button></div>` : ""}
      <div class="elig hidden"></div></div>`;
  }).join("");
  box.innerHTML = `<h2>Electives, breadth and general education: what counts where</h2>
    <p class="hint">Each of these rules accepts courses from certain departments or categories. Open one to see every course in your calendar year that counts, by department, with the ones you've taken ticked.</p>${rows}`;
}

function toggleElig(btn) {
  const holder = btn.closest(".req, .req-like, li");
  const panel = holder && holder.querySelector(".elig");
  if (!panel) return;
  if (!panel.classList.contains("hidden")) { panel.classList.add("hidden"); btn.textContent = "See every course that counts"; return; }
  panel.classList.remove("hidden");
  btn.textContent = "Hide the list";
  panel.dataset.rule = btn.dataset.elig;
  panel.innerHTML = `<div class="row"><input class="eligq" placeholder="Filter: a topic, a word in the title, or a code like HIST"></div><div class="eligbody"></div>`;
  const q = panel.querySelector(".eligq");
  q.oninput = () => { clearTimeout(q._t); q._t = setTimeout(() => fillElig(panel), 300); };
  fillElig(panel);
}

function fillElig(panel) {
  const query = panel.querySelector(".eligq").value.trim();
  const out = JSON.parse(api.eligible(panel.dataset.rule, "", query));
  const body = panel.querySelector(".eligbody");
  if (out.error) { body.innerHTML = `<p class="hint">${esc(out.error)}</p>`; return; }
  if (!out.total) { body.innerHTML = `<p class="hint">No course matches${query ? ` “${esc(query)}”` : ""}.</p>`; return; }
  body.innerHTML = `<p class="hint"><b>${out.total.toLocaleString()} course${out.total === 1 ? "" : "s"}</b> in ${out.departments} department${out.departments === 1 ? "" : "s"} count${out.total === 1 ? "s" : ""} toward this${query ? ` (matching “${esc(query)}”)` : ""}.
      ${out.taken ? `You've taken ${out.taken}.` : "You haven't taken any yet."} ${out.note ? esc(out.note) : ""}</p>
    <div class="depts">${out.groups.map((g) => deptBlock(g, out.summary || out.groups.length > 1)).join("")}</div>`;
  body.querySelectorAll("details.dept").forEach((d) => {
    const load = () => {
      if (!d.open || d.dataset.loaded) return;
      const one = JSON.parse(api.eligible(panel.dataset.rule, d.dataset.subject, query));
      d.querySelector(".dlist").innerHTML = courseRows((one.groups[0] || {}).courses || []);
      d.dataset.loaded = "1";
    };
    d.ontoggle = load;
    load();
  });
}

function deptBlock(g, collapsed) {
  const head = `<b>${esc(g.subject)}</b>${g.name ? ` ${esc(g.name)}` : ""} <span class="status">· ${g.count} course${g.count === 1 ? "" : "s"}</span>${g.taken ? ` <span class="chip done">✓ ${g.taken} taken</span>` : ""}`;
  const rows = g.courses ? courseRows(g.courses) : "";
  return `<details class="dept" data-subject="${esc(g.subject)}" ${g.courses ? 'data-loaded="1"' : ""} ${!collapsed || g.taken ? "open" : ""}>
    <summary>${head}</summary><div class="dlist">${rows || (g.courses ? "" : `<p class="status">Loading…</p>`)}</div></details>`;
}

function courseRows(list) {
  const pre = { met: ["good", "can take now"], pending: ["warn", "prerequisite in progress"], missing: ["bad", "missing prerequisite"], check: ["warn", "extra condition"] };
  return `<table class="courses elig-t"><tbody>${list.map((c) => {
    const mark = c.state === "done" ? `<span class="chip done">✓ taken</span>` : c.state === "in_progress" ? `<span class="chip in_progress">◔ in progress</span>`
      : c.state === "blocked" ? `<span class="chip grey">can't take</span>` : c.state ? `<span class="chip grey">${esc(c.state)}</span>` : "";
    const [cls, txt] = pre[c.prereq] || ["", ""];
    const where = c.state && c.counted_in && c.counted_in.length ? `<div class="where">counted toward ${esc(c.counted_in.join("; "))}</div>` : "";
    return `<tr class="${c.state === "done" || c.state === "in_progress" ? "took" : ""}"><td class="code"><b>${esc(c.course)}</b><div class="status">${c.credits} cr</div></td>
      <td>${esc(c.title)}${where}${c.note ? `<div class="where">${esc(c.note)}</div>` : ""}${!c.state ? `<div>${courseLinks(c.course, c.credits)}</div>` : ""}</td>
      <td class="st">${mark}${!c.state && txt ? `<span class="chip ${cls}" title="${esc(c.prereq_note)}">${txt}</span>` : ""}</td></tr>`;
  }).join("")}</tbody></table>`;
}

function myCourses(courses) {
  const NOT = { failed: "Failed", withdrawn: "Withdrawn", no_credit: "No credit (NCR)", audit: "Audit", no_grade: "No grade yet" };
  const counted = courses.filter((c) => !NOT[c.status]);
  const notCounted = courses.filter((c) => NOT[c.status]);
  const result = (c) => (c.source === "transfer" ? "Transfer credit" : c.status === "passed" ? "Passed" : "In progress");
  const rows = counted.map((c) => {
    const tags = c.counted_in.length ? c.counted_in.map((t) => `<span class="tagc">${esc(t)}</span>`).join("")
      : `<span class="tagc none">Not used by a requirement yet (counts toward total credits${c.level >= 3000 ? " and upper-level credits" : ""})</span>`;
    return `<tr class="${!c.counted_in.length ? "unused" : ""}"><th scope="row">${esc(c.course)}</th><td>${esc(c.title || (c.source === "transfer" ? "Transfer credit" : ""))}</td><td>${result(c)}</td><td>${tags}</td></tr>`;
  }).join("");
  $("mycourses").innerHTML = `<h2>Your courses and where each one counted</h2>
    <div class="tablewrap"><table class="courses"><thead><tr><th scope="col">Course</th><th scope="col">Title</th><th scope="col">Result</th><th scope="col">Counted toward</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${notCounted.length ? `<h3 class="notcounted">Not counted (${notCounted.length})</h3>
      <p class="hint">Failed, withdrawn and no-credit courses don't count toward any requirement. If you retake a course, only the latest attempt counts.</p>
      <div class="tablewrap"><table class="courses"><thead><tr><th scope="col">Course</th><th scope="col">Title</th><th scope="col">Why</th></tr></thead><tbody>
      ${notCounted.map((c) => `<tr><th scope="row">${esc(c.course)}</th><td>${esc(c.title)}</td><td><span class="tagc fail">${NOT[c.status]}</span></td></tr>`).join("")}</tbody></table></div>` : ""}`;
}

// ---------------------------------------------------------------- finder, course check, chat
function showCourses(rule, label) {
  $("finder").classList.remove("hidden");
  $("findertitle").textContent = label;
  $("finder").dataset.rule = rule;
  refreshCourses();
  $("finder").scrollIntoView({ behavior: "smooth" });
}

function refreshCourses() {
  const out = JSON.parse(api.courses_for($("finder").dataset.rule, $("topic").value, 60));
  if (out.error) { $("courselist").innerHTML = `<p class="hint">${esc(out.error)}</p>`; return; }
  let list = out.courses;
  if ($("onlymet").checked) list = list.filter((c) => c.prerequisites === "met");
  const pre = { met: ["good", "Prerequisites met"], pending: ["warn", "Prerequisite in progress"], missing: ["bad", "Missing prerequisite"], check: ["warn", "Extra condition to check"] };
  $("courselist").innerHTML = `<p class="hint">${out.total_matching} matching course(s). ${esc(out.note || "")}</p><div class="courses-list">` +
    list.map((c) => {
      const [cls, txt] = pre[c.prerequisites] || ["", c.prerequisites];
      return `<div class="course"><div class="t">${esc(c.course)} · ${esc(c.title)} <span class="msg">(${c.credits} cr)</span></div>
        <div class="msg">Counts because ${esc(c.counts_because)}.</div>
        <div class="chips"><span class="chip ${cls}" title="${esc(c.prereq_note)}">${txt}</span>
        ${c.also_helps.map((h) => `<span class="chip good">Also helps: ${esc(h)}</span>`).join("")}</div>
        ${c.prerequisites !== "met" ? `<div class="used">${esc(c.prereq_note)}</div>` : ""}
        <div>${courseLinks(c.course, c.credits)}</div></div>`;
    }).join("") + "</div>";
}

const PRE = { met: ["done", "Prereqs met"], pending: ["in_progress", "Prereq in progress"],
  missing: ["missing", "Missing a prereq"], same_term: ["missing", "Prereq same term"],
  check: ["grey", "Check conditions"], unknown: ["grey", "Prereqs not checked"] };
const preChip = (st) => { const [cls, txt] = PRE[st] || PRE.unknown; return `<span class="chip ${cls}">${txt}</span>`; };

function checkCount(codeArg) {
  if (typeof codeArg === "string") $("codeinput").value = codeArg;
  const out = JSON.parse(api.course_info($("codeinput").value));
  if (out.error) { $("countout").innerHTML = `<p class="hint">${esc(out.error)}</p>`; return; }
  const c = out.counts || {};
  const li = (h) => `<li><b>${esc(h.requirement)}</b>: ${esc(h.why)}</li>`;
  const state = out.state === "done" ? '<span class="chip done">You passed it</span>'
    : out.state === "in_progress" ? '<span class="chip in_progress">You\'re taking it</span>'
    : c.already_taken_or_excluded ? '<span class="chip missing">Excluded by a course you took</span>' : "";
  const codes = (list) => list.map((x) => `<button type="button" class="chip option" data-code="${esc(x)}">${esc(x)}</button>`).join("");
  $("countout").innerHTML = `<p><b>${esc(out.course)}</b> ${esc(out.title)} (${out.credits} cr) ${state}</p>
    ${out.state ? "" : `<p>${preChip(out.prereq)} ${esc(out.prereq_note)}</p>`}
    ${out.prereq_text ? `<p class="status">Calendar wording: ${esc(out.prereq_text)}</p>` : ""}
    ${out.exclusions.length ? `<p>Course credit exclusions (you can't get credit for both): ${esc(out.exclusions.join(", "))}</p>` : ""}
    ${out.not_open_to.length ? `<p>Not open to students with: ${esc(out.not_open_to.join(", "))}</p>` : ""}
    ${out.unlocks.length ? `<p>Leads to (${out.unlocks.length} course${out.unlocks.length === 1 ? " lists" : "s list"} it as a prerequisite):</p>
      <div class="chips">${codes(out.unlocks.slice(0, 30))}${out.unlocks.length > 30 ? `<span class="status">and ${out.unlocks.length - 30} more</span>` : ""}</div>` : ""}
    ${(c.counts_toward || []).length ? `<p>Would count toward:</p><ul>${c.counts_toward.map(li).join("")}</ul>` : "<p>It doesn't fill any open rule-checked requirement.</p>"}
    ${(c.does_not_count_toward || []).length ? `<p>Would not count toward:</p><ul>${c.does_not_count_toward.map(li).join("")}</ul>` : ""}
    ${c.double_count_warning ? `<p class="warnbox">${esc(c.double_count_warning)}</p>` : ""}
    ${out.description ? `<details><summary>Course description</summary><p>${esc(out.description)}</p></details>` : ""}
    <p>${courseLinks(out.course, out.credits)} <button type="button" class="small" data-addplan="${esc(out.course)}">Add to my plan</button></p>`;
}

// ---------------------------------------------------------------- plan ahead
function nextTerms(n) {
  // York's terms: Fall (September), Winter (January), Summer (May)
  const y = NOW.getFullYear(), m = NOW.getMonth();
  let t = m >= 8 ? ["Winter", y + 1] : m >= 4 ? ["Fall", y] : ["Summer", y];
  const out = [];
  for (let i = 0; i < n; i++) {
    out.push(`${t[0]} ${t[1]}`);
    t = t[0] === "Fall" ? ["Winter", t[1] + 1] : t[0] === "Winter" ? ["Summer", t[1]] : ["Fall", t[1]];
  }
  return out;
}

function termAfter(name) {
  const m = /(fall|winter|summer)\s+(\d{4})/i.exec(name || "");
  if (!m) return "";
  const t = m[1].toLowerCase(), y = +m[2];
  return t === "fall" ? `Winter ${y + 1}` : t === "winter" ? `Summer ${y}` : `Fall ${y}`;
}

function termRow(name, courses) {
  const used = [...document.querySelectorAll("#terms .tname")].map((x) => x.value);
  const div = document.createElement("div");
  div.className = "term";
  div.innerHTML = `<input class="tname" aria-label="Term name" value="${esc(name || termAfter(used[used.length - 1]) || nextTerms(used.length + 1).pop())}">
    <textarea class="tcourses" rows="2" aria-label="Courses for this term" placeholder="e.g. LE/EECS 3101, SC/MATH 2030">${esc(courses || "")}</textarea>
    <button class="small link" type="button">Remove</button>`;
  div.querySelector("button").onclick = () => div.remove();
  $("terms").append(div);
}

function readPlan() {
  return [...document.querySelectorAll("#terms .term")].map((d) => ({
    term: d.querySelector(".tname").value.trim(),
    courses: d.querySelector(".tcourses").value.split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean),
  })).filter((t) => t.courses.length);
}

function setPlan(terms) {
  $("terms").innerHTML = "";
  (terms.length ? terms : nextTerms(2).map((term) => ({ term, courses: [] })))
    .forEach((t) => termRow(t.term, t.courses.join(", ")));
}

const todoLine = (t) => `<li><span class="where">${esc(t.section)}${t.title && t.title !== t.section ? ` › ${esc(t.title)}` : ""}</span>
  ${t.missing.length ? esc(t.missing.slice(0, 4).join(", ")) + (t.missing.length > 4 ? ", …" : "") : t.need ? `${t.need} more credits` : ""}</li>`;
const doneCount = (s) => s.complete + s.in_progress;

function checkPlan() {
  const p = currentProgram(), terms = readPlan();
  if (!terms.length) { $("planout").innerHTML = '<p class="hint">Add at least one course to a term first.</p>'; return; }
  const out = JSON.parse(api.plan(p.pid, transcriptText(), JSON.stringify(terms), chosenLabels().join("|")));
  const b = out.before, a = out.after, need = a.credits.need;
  const cr = (s) => s.credits.done + s.credits.in_progress;
  const row = (r) => !r.found
    ? `<tr class="flag"><td>${esc(r.input)}</td><td colspan="2">${esc(r.note)}. Check the code.</td></tr>`
    : `<tr${r.note ? ' class="gone"' : ""}><td><b>${esc(r.course)}</b> ${esc(r.title)}</td>
        <td>${r.note ? esc(r.note) : `${preChip(r.prereq)}<div class="status">${esc(r.prereq_note)}</div>`}</td>
        <td>${r.note ? "" : r.counts_toward.length ? esc(r.counts_toward.join("; ")) : '<span class="status">an elective only, or nothing open</span>'}</td></tr>`;
  const flags = out.terms.flatMap((t) => t.courses).filter((r) => !r.found || ["missing", "same_term"].includes(r.prereq)).length;
  $("planout").innerHTML = `<div class="${flags ? "warnbox" : "okbox"}">After this plan: <b>${cr(a)}</b>${need ? ` of ${need}` : ""} credits (now ${cr(b)}),
      <b>${doneCount(a)}</b> of ${a.total} requirements done (now ${doneCount(b)}).
      ${flags ? `<b>${flags} course${flags === 1 ? " needs" : "s need"} a look</b> (prerequisite or code).` : "Every planned course's prerequisites are met in time."}</div>
    ${out.terms.map((t) => `<h3>${esc(t.term || "Term")} <span class="status">· ${t.credits} credits</span></h3>
      <div class="scroll"><table class="read"><thead><tr><th>Course</th><th>Prerequisites</th><th>Would count toward</th></tr></thead>
      <tbody>${t.courses.map(row).join("")}</tbody></table></div>`).join("")}
    ${out.finished_by_plan.length ? `<h3>This plan finishes</h3><ul class="wilist">${out.finished_by_plan.map(todoLine).join("")}</ul>` : ""}
    <h3>Still open after this plan (${a.still_to_do.length})</h3>
    ${a.still_to_do.length ? `<ul class="wilist">${a.still_to_do.map(todoLine).join("")}</ul>` : "<p>Nothing the checker can read. Confirm with an advisor.</p>"}
    ${a.rules_not_met.length ? `<p class="status">Graduation rules still not met: ${esc(a.rules_not_met.join(", "))}</p>` : ""}`;
}

function savePlan() {
  const p = currentProgram();
  const data = { tool: "York Degree Navigator (unofficial)", program: p ? p.title : "", year: $("year").value, terms: readPlan() };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "degree-plan.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

async function openPlan(file) {
  try {
    const data = JSON.parse(await file.text());
    const terms = (Array.isArray(data.terms) ? data.terms : []).slice(0, 20).map((t) => ({
      term: String(t.term || "").slice(0, 40),
      courses: (Array.isArray(t.courses) ? t.courses : []).slice(0, 12).map((c) => String(c).slice(0, 30)) }));
    if (!terms.length) throw new Error("no terms");
    setPlan(terms);
    const p = currentProgram();
    const other = (data.program && p && data.program !== p.title) || (data.year && data.year !== $("year").value);
    $("planout").innerHTML = other ? `<p class="warnbox">This plan was made for ${esc(data.program || "another program")} (${esc(data.year || "")}). It's loaded; check it against your current program.</p>` : "";
  } catch {
    $("planout").innerHTML = '<p class="hint">That file isn\'t a plan saved from this page.</p>';
  }
}

function addToPlan(code) {
  const boxes = document.querySelectorAll("#terms .tcourses");
  if (!boxes.length) termRow();
  const box = [...document.querySelectorAll("#terms .tcourses")].pop();
  box.value = box.value.trim() ? `${box.value.trim()}, ${code}` : code;
  $("planner").scrollIntoView({ behavior: "smooth" });
  box.focus({ preventScroll: true });
}

// ---------------------------------------------------------------- what if I switched programs?
function whatIfSearch() {
  const hits = rankPrograms($("wisearch").value);
  const cur = currentProgram();
  const shown = (hits || []).filter((p) => !cur || p.pid !== cur.pid).slice(0, 12);
  $("wihits").innerHTML = !hits ? "" : shown.length
    ? shown.map((p) => `<button class="hit" data-wpid="${esc(p.pid)}">${esc(p.title)} <span class="fac">${esc(p.facName)}</span></button>`).join("")
    : '<span class="hint">No program matches. Try fewer words.</span>';
}

function runWhatIf(pid) {
  const p = currentProgram(), q = PROGS.find((x) => x.pid === pid);
  const out = JSON.parse(api.what_if(p.pid, pid, transcriptText(), chosenLabels().join("|")));
  if (out.error) { $("wiout").innerHTML = `<p class="hint">${esc(out.error)}</p>`; return; }
  const col = (s) => `<div class="wicol"><h3>${esc(s.program)}</h3>
    <p><b>${s.credits.done}</b>${s.credits.need ? ` of ${s.credits.need}` : ""} credits done${s.credits.in_progress ? ` (+${s.credits.in_progress} in progress)` : ""}</p>
    <p><b>${doneCount(s)}</b> of ${s.total} requirements done or in progress · <b>${s.still_to_do.length}</b> still to do${s.ask_advisor ? ` · ${s.ask_advisor} to ask an advisor` : ""}</p>
    ${s.rules_not_met.length ? `<p class="status">Graduation rules not met yet: ${esc(s.rules_not_met.join(", "))}</p>` : ""}
    <ul class="wilist">${s.still_to_do.slice(0, 10).map(todoLine).join("")}</ul>
    ${s.still_to_do.length > 10 ? `<p class="status">and ${s.still_to_do.length - 10} more</p>` : ""}</div>`;
  $("wihits").innerHTML = "";
  $("wiout").innerHTML = `<div class="wigrid">${col(out.current)}${col(out.other)}</div>
    <p class="status">Streams and options in ${esc(q ? q.name : "the other program")} are picked automatically. Switching programs needs your Faculty's approval.</p>
    <div class="row"><button type="button" id="wiswitch">Check my degree in this program instead</button></div>`;
  $("wiswitch").onclick = async () => { selectProgram(pid); $("wiout").innerHTML = ""; $("wisearch").value = ""; await runAudit(); };
}

function addMsg(cls, text) {
  const d = document.createElement("div");
  d.className = "m " + cls;
  d.textContent = text;
  $("messages").appendChild(d);
  $("messages").scrollTop = 1e9;
}

async function ask() {
  const q = $("question").value.trim();
  const key = $("apikey").value.trim();
  if (!q) return;
  if (!key) { addMsg("bot", "Add an Anthropic API key above to use the assistant. Everything else on this page works without it."); return; }
  $("question").value = "";
  addMsg("user", q);
  if (chunksFor !== loadedYear) {
    addMsg("tool", "loading the calendar text for search…");
    const text = await fetch(`data/${yearInfo().slug}/chunks.json`, NOCACHE).then((r) => r.text());
    api.set_chunks(text);
    chunksFor = loadedYear;
  }
  const spec = JSON.parse(api.agent_spec());
  chatMsgs.push({ role: "user", content: q });
  try {
    for (let step = 0; step < 6; step++) {
      const r = await fetch("https://api.anthropic.com/v1/messages", {
        method: "POST",
        headers: { "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json",
          "anthropic-dangerous-direct-browser-access": "true" },
        body: JSON.stringify({ model: $("model").value.trim(), max_tokens: 1500, system: spec.system, tools: spec.tools, messages: chatMsgs }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error?.message || r.status);
      chatMsgs.push({ role: "assistant", content: j.content });
      const uses = j.content.filter((b) => b.type === "tool_use");
      if (!uses.length) {
        addMsg("bot", j.content.filter((b) => b.type === "text").map((b) => b.text).join("\n"));
        return;
      }
      const results = uses.map((u) => {
        addMsg("tool", `checked: ${u.name} ${Object.values(u.input || {}).join(" ")}`);
        return { type: "tool_result", tool_use_id: u.id, content: String(api.tool(u.name, JSON.stringify(u.input || {}))).slice(0, 12000) };
      });
      chatMsgs.push({ role: "user", content: results });
    }
    addMsg("bot", "I couldn't finish within the step limit. Try a narrower question.");
  } catch (e) {
    addMsg("bot", "The AI request failed: " + e.message);
    chatMsgs = [];
  }
}

// ---------------------------------------------------------------- wiring
document.addEventListener("click", (e) => {
  const el = e.target.closest("button[data-elig]");
  if (el) { e.preventDefault(); toggleElig(el); return; }
  const b = e.target.closest("button[data-rule]");
  if (b) { e.preventDefault(); showCourses(b.dataset.rule, b.dataset.label); return; }
  const h = e.target.closest("button.hit");
  if (h) { e.preventDefault(); selectProgram(h.dataset.pid); return; }
  const g = e.target.closest("button[data-goto]");
  if (g) { e.preventDefault(); renderOptions(); go(+g.dataset.goto); }
});
document.querySelectorAll(".stepper li").forEach((li) => {
  li.querySelector("button").onclick = () => {
    const n = +li.dataset.step;
    if (n === 1) go(1);
    else if (n === 2 && currentProgram()) toOptions();
    else if (n === 3 && currentProgram()) go(3);
    else if (n === 4 && lastAudit) go(4);
  };
});
$("year").onchange = () => { setYearPrograms(); showCoverage(); fetchYear(yearInfo().slug); prepareYear(); };
$("degree").onchange = fillFaculties;
$("faculty").onchange = fillNames;
$("progname").onchange = fillTypes;
$("progtype").onchange = showChosen;
$("progsearch").oninput = searchPrograms;
$("to2").onclick = toOptions;
$("back1").onclick = () => go(1);
$("to3").onclick = () => { go(3); suggest(); };
$("back2").onclick = () => { renderOptions(); go(2); };
$("pick").onclick = () => $("file").click();
$("file").onchange = () => readFiles($("file").files);
const drop = $("drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); readFiles(e.dataTransfer.files); };
document.addEventListener("paste", (e) => {
  if (STEP !== 3) return;
  const imgs = [...(e.clipboardData?.items || [])].filter((i) => i.type.startsWith("image/")).map((i) => i.getAsFile());
  if (imgs.length) { e.preventDefault(); readFiles(imgs); }
});
$("transcript").oninput = () => { clearTimeout(window._t); window._t = setTimeout(async () => { await engine(); previewText($("transcript").value); }, 500); };
$("run").onclick = runAudit;
$("traddbtn").onclick = addTransfer;
$("trhave").onchange = () => $("trform").classList.toggle("hidden", !$("trhave").checked);
$("sample").onclick = async () => {
  const ds = PROGS.find((p) => /^Data Science - Bachelor of Science - Honours$/.test(p.title));
  if (ds) selectProgram(ds.pid);
  await engine();
  OPTS = JSON.parse(api.options(ds ? ds.pid : currentProgram().pid));
  CHOSEN = OPTS.map(() => "auto");
  $("transcript").value = SAMPLE;
  $("pastebox").open = true;
  previewText(SAMPLE);
  go(3);
  $("readcount").textContent = "Sample: a made-up 4th-year Data Science student.";
};
$("major").oninput = () => { $("major").dataset.user = "1"; };
$("major").onchange = () => lastAudit && runAudit();
$("topic").oninput = refreshCourses;
$("onlymet").onchange = refreshCourses;
$("countbtn").onclick = () => checkCount();
$("countout").onclick = (e) => {
  const b = e.target.closest("[data-code],[data-addplan]");
  if (b && b.dataset.code) checkCount(b.dataset.code);
  else if (b) addToPlan(b.dataset.addplan);
};
$("addterm").onclick = () => termRow();
$("plancheck").onclick = checkPlan;
$("plansave").onclick = savePlan;
$("planload").onclick = () => $("planfile").click();
$("planfile").onchange = () => { if ($("planfile").files[0]) openPlan($("planfile").files[0]); $("planfile").value = ""; };
$("wisearch").oninput = whatIfSearch;
$("wihits").onclick = (e) => { const b = e.target.closest("[data-wpid]"); if (b) runWhatIf(b.dataset.wpid); };
$("codeinput").onkeydown = (e) => { if (e.key === "Enter") checkCount(); };
$("ask").onclick = ask;
$("question").onkeydown = (e) => { if (e.key === "Enter") ask(); };
$("copy").onclick = () => navigator.clipboard.writeText($("summarytext").value);
setPlan([]);
boot();
