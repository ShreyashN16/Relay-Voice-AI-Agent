const $ = (id) => document.getElementById(id),
  esc = (x) =>
    String(x ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
let data,
  id = "V01",
  page = 0,
  hi = false,
  auto = false,
  rec,
  audio,
  seq = 0,
  busy = false,
  timer;
const pages = ["Call studio", "Schedule", "Human review", "Activity"];
const paths = [
  "M6 3h12v18H6z M9 8h6M9 12h6M9 16h4",
  "M21 12a9 9 0 1 1-9-9 M8 11l4 4 9-10",
  "M12 4L2 21h20L12 4M12 10v4M12 17v.1",
  "M3 7h18M3 12h14M3 17h10",
  "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
  "M3 12h17M14 5l7 7-7 7",
  "M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8M19 5q7 7 0 14",
];
const icon = (n) =>
  '<svg viewBox="0 0 24 24"><path d="' + paths[n] + '"/></svg>';
const tag = (s) => '<span class="tag ' + esc(s) + '">' + esc(s) + "</span>";
const current = () => data.visits.find((v) => v.id == id);
function toast(t) {
  $("toast").textContent = t;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4200);
}
async function api(url, body) {
  const r = await fetch(
    "/api/" + url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const a = await r.json();
  if (!r.ok) throw Error(a.detail || "Request failed");
  return a;
}
async function refresh() {
  data = await api("state");
  if(!current()) id=data.visits[0].id;
  render();
}
function go(p, i) {
  if (busy) return;
  stop();
  page = p;
  id = i || id;
  render();
}
function details(n) {
  $("jsonbox").innerHTML =
    "<div class=row><h2>Turn record</h2><button onclick=\"$('jsonbox').close()\">Close</button></div><pre>" +
    esc(JSON.stringify(data.logs[n], null, 2)) +
    "</pre>";
  $("jsonbox").showModal();
}
function render() {
  const vs = data.visits,
    v = current(),
    reviews = vs.filter((x) => x.thread),
    questions = vs.flatMap(x=>(x.details.questions||[]).map(q=>({visit:x.id,name:x.name,...q}))),
    ls = data.logs.filter((x) => x.visit === id),
    last = ls.at(-1),
    ready = (x) => ["Confirmed", "Rescheduled"].includes(x.status);
  $("tabs").innerHTML = pages
    .map(
      (t, i) =>
        '<button class="' +
        (page === i ? "sel" : "") +
        '" onclick="go(' +
        i +
        ')">' +
        t +
        (i === 2 && (reviews.length || questions.length) ? " · " + reviews.length + (questions.length ? " + "+questions.length+" questions":"") : "") +
        "</button>",
    )
    .join("");
  const shortDay = (iso) =>
    iso
      ? new Date(iso + "T12:00:00").toLocaleDateString("en-IN", {
          weekday: "short",
          day: "numeric",
          month: "short",
        })
      : "";
  const baseDay = vs.find((x) => x.status === "Booked")?.day || v.day;
  $("date").textContent =
    "Pune  /  " +
    new Date(v.day + "T12:00:00").toLocaleDateString("en-IN", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  $("title").textContent = pages[page];
  $("counters").innerHTML = [
    ["Reserved slots", vs.filter(x=>x.tech).length],
    ["Dispatch ready", vs.filter(ready).length],
    ["Human review", reviews.length],
    ["Waiting list", vs.filter((x) => x.status === "Waiting").length],
  ]
    .map(
      ([s, n], i) =>
        "<div class=stat><i>" +
        icon(i) +
        "</i><div><strong>" +
        n +
        "</strong><small>" +
        s +
        "</small></div></div>",
    )
    .join("");
  $("foot").innerHTML =
    "Mock campaign &nbsp; / &nbsp; " +
    (Object.entries(data.providers)
      .filter(([n, x]) => x.configured)
      .map(([n]) => n)
      .join(" + ") || "Local rules") +
    " &nbsp; / &nbsp; Audio • " +
    (useBrowser
      ? "Browser mic"
      : data.stt && localStorage.relayLocal !== "1"
        ? "Cloud + local fallback"
        : "Local mic") +
    " &nbsp; / &nbsp; " +
    (data.pg ? "PostgreSQL" : "SQLite") +
    " · " +
    (data.mongo
      ? "MongoDB <button class=link onclick=\"api('sync',{}).then(refresh)\">Sync (" +
        data.pending +
        ")</button>"
      : "Local event log");
  let html = "";
  if (page === 0) {
    const disabled =
      v.thread || ["Held", "Waiting", "Cancelled"].includes(v.status);
    const intro = hi
      ? "कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2 या समय बदलने के लिए 3 दबाएँ।"
      : "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.";
    html = `<div class=studio><div class=panel><div class="row pad"><h2>Visit queue</h2><small>${vs.length} records</small></div><div class=queue id=queue>${vs
      .map(
        (x) =>
          `<button class="person ${x.id === id ? "active" : ""}" onclick="go(0,'${x.id}')"><span class=avatar>${x.name
            .split(" ")
            .slice(0,2).map((a) => esc(a[0]))
            .join(
              "",
            )}</span><span>${esc(x.name)}<small>${x.id} · ${x.appliance}</small></span>${tag(x.status)}</button>`,
      )
      .join("")}</div></div>
 <div class=stack><div class=hero><div class=row><span class=label id=mode>● &nbsp; Voice simulator</span><select onchange="stop();hi=this.value==='hi';render()"><option>English</option><option value=hi ${hi ? "selected" : ""}>हिन्दी</option></select></div>
 <h2>${esc(v.name)}</h2><small>${v.appliance} repair &nbsp; / &nbsp; ${shortDay(v.day)} &nbsp; / &nbsp; ${data.slots[v.slot] || "Unassigned"}</small>
 <div class=wave id=wave>${Array.from({ length: 55 }, (_, i) => '<b style="height:' + Math.round(4 + 60 * (1 - Math.abs(i - 27) / 28) * (0.18 + 0.82 * Math.abs(Math.sin(i * 0.59) * Math.cos(i * 0.19)))) + "px;animation-delay:-" + i * 0.132 + 's"></b>').join("")}</div>
 <div id=micChoice hidden><label for=winSource id=pathName>Windows mic</label><select id=winSource onchange="chooseInput(this.value)"></select></div><div class=levels><i id=level></i></div><div id=guide role=status>${ready(v) ? "Visit confirmed. Replay the summary or select another customer." : v.thread ? "Waiting for human review." : "You can give the time, problem and area together."}</div><div class=controls>${disabled ? '<button class=lime onclick="go(2)">View human review</button>' : `<button id=talk class=quiet onclick="talk()">${icon(4)} Speak</button><button class=lime onclick="startVoice()">${demo ? "Stop demo" : auto ? "End voice" : ready(v) ? "Replay summary" : ls.length ? "Resume voice" : "Start voice call"}</button>`}<button class=quiet aria-label="Replay reply" onclick="replay()">${icon(6)}</button></div><div id=timing></div></div>
 <div class="panel pad"><div class=row><h2>Keypad</h2><button class=link id=record onclick="manualTurn()">Record &amp; send</button><button class=link onclick="send('no answer')">No answer</button></div><div class=keys>${Array.from({ length: 9 }, (_, i) => `<button onclick="send('${i + 1}')">${i + 1}<small>${["Confirm", "Cancel", "Reschedule"][i] || ""}</small></button>`).join("")}</div>
 <form class=send onsubmit="event.preventDefault();send($('msg').value)"><input autocomplete=off id=msg placeholder="Type a customer reply…" maxlength=900><button aria-label=Send class=green>${icon(5)}</button></form></div></div>
 <div class=panel><div class="row pad"><h2>Conversation</h2>${tag(v.status)}</div><div class=messages id=messages>
 ${ls[0]?.input === "start" ? "" : "<small>Relay</small><div class=bubble>" + intro + "</div>"}
 ${ls.map((l) => (l.input === "start" ? "" : '<div style="text-align:right"><small>' + esc(v.name.split(" ")[0]) + '</small></div><div class="bubble mine">' + esc(l.input) + "</div>") + "<small>Relay · " + l.ms + " ms</small><div class=bubble>" + esc(l.reply) + "</div>").join("")}</div>
 <div class="fields pad"><div class=row><h2>Visit details</h2>${last ? `<button class=link onclick="details(${data.logs.indexOf(last)})">JSON</button>` : ""}</div>
 ${["Problem", "Landmark", "Slot"].map((k, i) => "<div class=row><small>" + k + "</small><span>" + esc((i === 2 ? data.slots[v.details.slot] : v.details[k.toLowerCase()]) || "—") + "</span></div>").join("")}<p>${esc(v.reason)}</p></div></div></div>`;
  } else if (page === 1) {
    html =
      '<div class="panel pad scroll"><div class=row><h2>Technician schedule</h2><small>Only green cards are ready to dispatch</small></div><br><div class=grid><small>IST</small>' +
      data.techs
        .map(
          (t) =>
            "<div><b>" +
            t.name +
            "</b><br><small>" +
            t.skills +
            "</small></div>",
        )
        .join("") +
      data.slots
        .map(
          (s, i) =>
            "<b>" +
            s +
            "</b>" +
            data.techs
              .map((t) => {
                let xs = vs.filter((r) => r.tech === t.id && r.slot === i);
                if (!xs.length) return "<div class=cell>Open</div>";
                const card = (x) =>
                  `<button class="cell ${ready(x) ? "ready" : ""}" onclick="go(0,'${x.id}')">${esc(x.name)}<br><small>${x.appliance} · ${x.id}${x.day !== baseDay ? " · " + shortDay(x.day) : ""}</small><br>${tag(x.status)}</button>`;
                return xs.length === 1
                  ? card(xs[0])
                  : `<div style="display:grid;gap:6px">${xs.map(card).join("")}</div>`;
              })
              .join(""),
        )
        .join("") +
      "</div><br><h2>Waiting list</h2>" +
      vs
        .filter((x) => x.position)
        .map(
          (x) =>
            `<div class="row review"><b>${esc(x.name)} · ${x.appliance}</b>${data.slots[x.preferred]}${tag(x.status)}<button onclick="go(0,'${x.id}')">Open visit</button></div>`,
        )
        .join("") +
      "</div>";
  } else if (page === 2) {
    html =
      "<div class=panel>" +
      (questions.length ? '<div class="pad"><h2>Questions for the team</h2><p>Customers can continue scheduling while these questions are open.</p></div>'+
      questions.map(q=>`<div class="row review"><b>${esc(q.name)}</b><span>${esc(q.text)}</span><button onclick="closeQuestion('${q.visit}','${q.id}')">Mark answered</button></div>`).join("") : "")+
      (reviews
        .sort(
          (a, b) => Number(b.status == "Urgent") - Number(a.status == "Urgent"),
        )
        .map(
          (x) =>
            `<div class=review><div class=row><h2>${esc(x.name)} · ${x.id}</h2>${tag(x.status)}</div><p>${esc(x.reason)}<br><small>${esc(data.logs.filter((l) => l.visit === x.id).at(-1)?.input)}</small></p><button onclick="go(0,'${x.id}')">Transcript</button> <button class=green onclick="resolveCase('${x.id}','hold')">Take ownership</button> ${x.suppressed || x.status === "Urgent" ? "" : `<button onclick="resolveCase('${x.id}','reopen')">Resume call</button>`} <button onclick="resolveCase('${x.id}','cancel')">Verified cancellation</button></div>`,
        )
        .join("") || "<div class=pad>No blocked calls.</div>") +
      "</div>";
  } else
    html =
      "<div class=panel>" +
      ([...data.logs]
        .reverse()
        .map(
          (l) =>
            `<div class="row review"><b>${l.visit}</b><span>${tag(l.previous)} → ${tag(l.status)}</span><span>${esc(l.reason)}</span><small>${l.engine} · ${l.ms} ms</small><button onclick="details(${data.logs.indexOf(l)})">Inspect JSON</button></div>`,
        )
        .join("") ||
        "<div class=pad>Run a call to see its decision history.</div>") +
      "</div>";
  if(page===1){
    const offered=vs.filter(x=>x.status==="Offered").length;
    const recovered=vs.filter(x=>x.position && ready(x)).length;
    const pending=vs.filter(x=>x.tech && !ready(x)).length;
    html='<div class="panel pad impact"><b>Dispatch overview</b><span>'+pending+' reserved, awaiting action</span><span>'+offered+' open offers</span><span>'+recovered+' waitlist confirmations</span></div>'+html;
  }
  $("work").innerHTML = html;
  showInputs();
  statusLine();
  if (!page) {
    $("messages").scrollTop = 99999;
    $("queue").scrollTop = Math.max(
      0,
      $("queue").querySelector(".active").offsetTop -
        $("queue").firstChild.offsetTop -
        122,
    );
  }
}
function mode(t) {
  if ($("mode")) {
    $("mode").textContent = t;
    $("wave").classList.toggle("moving", t !== "Voice simulator");
  }
}
let context,
  stream,
  source,
  capture,
  frames,
  request,
  playing,
  voiceTimer,
  demoRun = 0,
  demo = false;
let stats = {},
  level = 0,
  browserOnly = false,
  voiceText = "",
  useBrowser = localStorage.relayBrowser === "1";
function statusLine() {
  const box = $("timing");
  if (box)
    box.textContent =
      Object.values(stats).join("  ·  ") ||
      (["Confirmed","Rescheduled"].includes(current().status) ? "Dispatch ready" : "Say one, two or three, or use the keypad");
}
let speechEnd = null;
function timing(key, label, t) {
  if(key==="play" && speechEnd!==null){
    const latency=Math.round(performance.now()-speechEnd);
    stats.response="Reply ~"+latency+" ms";
    if(!demo && latency>0) recordLatency(id,latency);
    speechEnd=null;
  }
  stats[key] = label + " " + Math.round(performance.now() - t) + " ms";
  statusLine();
}
function release() {
  stopWindows();
  if (capture) {
    if (capture.port) capture.port.onmessage = null;
    else capture.onaudioprocess = null;
    capture.disconnect();
    capture = null;
  }
  source?.disconnect();
  source = null;
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
}
function pauseInput() {
  if (
    nativeSocket?.readyState === WebSocket.OPEN &&
    nativeSocket.device &&
    nativeSocket.turnToken !== null
  ) {
    nativeSocket.turnToken = null;
    nativeSocket.send("pause");
  }
}
function silence() {
  if (!auto || !nativeSocket?.device) stopWindows();
  else pauseInput();
  seq++;
  clearTimeout(voiceTimer);
  request?.abort();
  request = null;
  if (rec) {
    rec.onend = rec.onerror = rec.onresult = null;
    rec.abort();
    rec = null;
  }
  frames = null;
  if ($("record")) $("record").textContent = "Record & send";
  if (playing) {
    playing.onended = null;
    playing.stop();
    playing = null;
  }
  window.speechSynthesis?.cancel();
  mode("Voice simulator");
  if ($("talk")) $("talk").innerHTML = icon(4) + " Speak";
}
function stop() {
  speechEnd=null;
  reviewed = false;
  demoRun++;
  demo = false;
  auto = false;
  silence();
  release();
  browserOnly = false;
  if (context) {
    context.close().catch(() => {});
    context = null;
  }
}
function unlock() {
  if (!context && window.AudioContext) context = new AudioContext();
  if (context?.state === "suspended") context.resume().catch(() => {});
}
function words(t) {
  const labels = hi
    ? [
        "सुबह नौ से ग्यारह बजे",
        "ग्यारह से दोपहर एक बजे",
        "दोपहर दो से चार बजे",
        "शाम चार से छह बजे",
      ]
    : [
        "nine to eleven in the morning",
        "eleven A M to one P M",
        "two to four in the afternoon",
        "four to six in the evening",
      ];
  data.slots.forEach((s, i) => (t = t.replaceAll(s, labels[i])));
  return t
    .replaceAll("·", ", ")
    .replaceAll("₹299", "299 rupees")
    .replaceAll("₹599", "599 rupees")
    .replace(/\bAC\b/g, "A C")
    .replaceAll("Washer", "washing machine")
    .replaceAll("Fridge", "fridge");
}
function speak(text, then, customer = false) {
  silence();
  const token = seq,
    t = performance.now(),
    utterance = words(text);
  voiceText = text;
  note(
    customer
      ? "Demo customer"
      : "Tap Speak to interrupt. Wait for Listening to answer.",
  );
  mode(customer ? "Customer" : "Preparing voice…");
  let ended = false;
  function done() {
    if (ended || token !== seq) return;
    ended = true;
    clearTimeout(voiceTimer);
    mode("Voice simulator");
    if (!then) note("Tap Speak to reply or replay the last response.");
    if (then)
      voiceTimer = setTimeout(() => {
        if (token === seq) then();
      }, 55);
  }
  function browser() {
    if (token !== seq) return;
    if (!window.speechSynthesis) {
      toast("Playback unavailable. Use the transcript.");
      done();
      return;
    }
    const u = new SpeechSynthesisUtterance(utterance);
    u.lang = hi ? "hi-IN" : "en-IN";
    u.rate = customer ? 1.04 : 1.06;
    u.pitch = customer ? 0.88 : 1;
    const voices = speechSynthesis
      .getVoices()
      .filter((v) => v.lang.startsWith(hi ? "hi" : "en"));
    u.voice =
      (customer ? voices[1] : voices.find(v=>v.localService && v.lang===u.lang)) ||
      voices.find(v=>v.localService) || voices.find(v=>v.lang===u.lang) ||
      voices[0] ||
      null;
    u.onstart = () => {
      if (token === seq) {
        mode(customer ? "Customer" : "Speaking");
        timing("play", "Browser", t);
      }
    };
    u.onend = done;
    u.onerror = () => {
      if (token === seq) {
        toast("Browser voice unavailable. Check speaker settings.");
        done();
      }
    };
    voiceTimer = setTimeout(
      () => {
        if (token === seq) {
          done();
          speechSynthesis.cancel();
        }
      },
      Math.max(4300, utterance.length * 95),
    );
    speechSynthesis.speak(u);
  }
  if (
    !data.voice ||
    useBrowser ||
    customer ||
    !context ||
    (localStorage.relayVoice !== "cloud" &&
      window.speechSynthesis &&
      speechSynthesis
        .getVoices()
        .some((v) => v.lang.startsWith(hi ? "hi" : "en")))
  )
    return browser();
  request = new AbortController();
  voiceTimer = setTimeout(
    () => {
      if (token === seq) request?.abort();
    },
    localStorage.relayVoice === "cloud" ? 5000 : 1800,
  );
  fetch("/api/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: utterance, hi }),
    signal: request.signal,
  })
    .then(async (r) => {
      if (!r.ok) throw Error();
      const buf = await r.arrayBuffer();
      if (token !== seq) return;
      const decoded = await context.decodeAudioData(buf);
      if (token !== seq) return;
      if (context.state !== "running") throw Error();
      clearTimeout(voiceTimer);
      playing = context.createBufferSource();
      playing.buffer = decoded;
      playing.connect(context.destination);
      playing.onended = () => {
        playing = null;
        done();
      };
      playing.start();
      mode("Speaking");
      timing("play", "Gnani", t);
    })
    .catch(() => {
      if (token === seq) {
        clearTimeout(voiceTimer);
        toast("Switching to browser playback. See Voice check.");
        browser();
      }
    });
}
function replay() {
  unlock();
  const line = [...document.querySelectorAll(".bubble")].at(-1)?.textContent;
  if (line) speak(line, auto ? listen : null);
}
function trouble(message) {
  stop();
  render();
  toast(message);
}
function listen() {
  silence();
  if ((data.stt || data.offline) && !browserOnly && !useBrowser)
    return captureTurn();
  const R = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!R)
    return trouble(
      "No browser recognition. Configure Gnani or Groq, or use Chrome.",
    );
  const token = seq;
  mode("Listening…");
  rec = new R();
  rec.lang = hi ? "hi-IN" : "en-IN";
  rec.interimResults = true;
  rec.onresult = (e) => {
    if (token !== seq) return;
    const r = e.results[0];
    $("msg").value = r[0].transcript;
    if (r.isFinal) {
      stats.mic = "Browser mic";
      if (/(?:\bcancel\b|रद्द|कैंसिल)|^(two|2|दो)[.!। ]*$/i.test(r[0].transcript.trim())) {
        silence(); reviewed=true; mode("Check transcript");
        note("Review the transcript, then press Enter to send.");$("msg").focus();return;
      }
      send(r[0].transcript, true);
    }
  };
  rec.onerror = (e) => {
    if (token === seq)
      trouble("Mic " + e.error + " • check permissions or select cloud audio.");
  };
  rec.onend = () => {
    if (token === seq) recover("No reply detected.", false);
  };
  try {
    rec.start();
  } catch {
    trouble("Microphone could not start. Try Voice check.");
  }
}
let lastSample,
  retries = 0,
  reviewed = false;
const device = () => localStorage.relayDevice || "";
function note(message) {
  const out = $("jsonbox").open ? $("checkResult") : $("guide");
  if (out) out.textContent = message;
}
async function devices() {
  if (!$("devices") || !navigator.mediaDevices) return;
  const list = (await navigator.mediaDevices.enumerateDevices()).filter(
    (x) => x.kind === "audioinput" && x.deviceId && x.deviceId !== "default",
  );
  if (!$("devices")) return;
  $("devices").innerHTML =
    '<option value="">System default</option>' +
    list
      .map(
        (x, i) =>
          '<option value="' +
          esc(x.deviceId) +
          '">' +
          esc(x.label || "Microphone " + (i + 1)) +
          "</option>",
      )
      .join("");
  $("devices").value = list.some((x) => x.deviceId === device())
    ? device()
    : "";
}
function inputError(e) {
  return (
    {
      NotAllowedError:
        "Microphone permission blocked. Allow access in the address bar and Windows Privacy settings.",
      NotFoundError: "No input device. Connect a mic and reopen Voice check.",
      NotReadableError:
        "The microphone is busy. Close other recording apps or pick another device.",
    }[e.name] || e.message
  );
}
async function openMic(token) {
  if (!navigator.mediaDevices?.getUserMedia)
    throw Error("Use the loopback address printed by the Relay launcher.");
  unlock();
  if (!stream?.active) {
    release();
    const raw = localStorage.relayRaw === "1";
    const cfg = {
      echoCancellation: !raw,
      noiseSuppression: false,
      autoGainControl: !raw,
    };
    if (device()) cfg.deviceId = { exact: device() };
    let mic;
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: cfg });
    } catch (e) {
      if (
        !["NotFoundError", "OverconstrainedError"].includes(e.name) ||
        !device()
      )
        throw e;
      localStorage.removeItem("relayDevice");
      mic = await navigator.mediaDevices.getUserMedia({ audio: true });
    }
    if (token !== seq) {
      mic.getTracks().forEach((t) => t.stop());
      return false;
    }
    stream = mic;
    devices().catch(() => {});
  }
  if (!capture) {
    const ctx = context;
    await ctx.resume();
    if (token !== seq) return false;
    source = ctx.createMediaStreamSource(stream);
    try {
      await ctx.audioWorklet.addModule("/mic.js");
      if (token !== seq) return false;
      capture = new AudioWorkletNode(ctx, "capture");
      capture.port.onmessage = (e) => frames?.pushFrame(e.data);
    } catch (e) {
      if (token !== seq) return false;
      capture = ctx.createScriptProcessor(1024, 1, 1);
      capture.onaudioprocess = (e) =>
        frames?.pushFrame(e.inputBuffer.getChannelData(0).slice());
    }
    source.connect(capture);
    capture.connect(ctx.destination);
  }
  return true;
}
// Downmix is done in the audio worklet. Use native device rate, then average to 16 kHz.
function prepareClip(chunks, rate) {
  const n = chunks.reduce((s, a) => s + a.length, 0),
    source = new Float32Array(n);
  let i = 0,
    peak = 0;
  for (const a of chunks) {
    source.set(a, i);
    i += a.length;
    for (const v of a) peak = Math.max(peak, Math.abs(v));
  }
  const out = new Float32Array(Math.floor((n * 16000) / rate) + 6400);
  const gain = Math.min(150, 0.8 / Math.max(peak, 0.000001));
  for (let j = 0; j < out.length - 6400; j++) {
    const first = Math.floor((j * rate) / 16000),
      end = Math.max(first + 1, Math.floor(((j + 1) * rate) / 16000));
    let acc = 0;
    for (let k = first; k < end; k++) acc += source[k] || 0;
    out[j + 2400] = (acc * gain) / (end - first);
  }
  return wav([out]);
}
function meter(volume) {
  const power = Math.max(
    0,
    Math.min(1, (20 * Math.log10(volume + 1e-8) + 86) / 70),
  );
  if ($("meter")) $("meter").value = power;
  if ($("level")) $("level").style.width = power * 100 + "%";
  if ($("wave")) $("wave").style.setProperty("--power", 0.13 + power);
}
function recover(message, test, retry = true) {
  silence();
  meter(0);
  note(message);
  if (test) {
    release();
    return;
  }
  if (auto && retry && retries++ < 1) {
    speak(
      hi
        ? "मुझे साफ़ सुनाई नहीं दिया। एक बार फिर बोलिए।"
        : "I missed that. Could you say it again?",
      listen,
    );
  } else {
    stop();
    render();
    note(message);
  }
}
async function captureTurn(test = false, manual = false) {
  const token = seq;
  mode("Opening mic…");
  let native = null;
  try {
    if (nativeMode()) {
      unlock();
      native = await nativeCapture(token);
      if (token !== seq || !native) return;
    } else if (!(await openMic(token))) return;
  } catch (e) {
    if (token === seq) recover(inputError(e), test, false);
    return;
  }
  const rate = native?.rate || context.sampleRate;
  const label =
    native?.label || stream.getAudioTracks()[0]?.label || "Microphone";
  mode(manual ? "Recording" : "Listening");
  note(
    (manual ? "Tap Send now when finished. " : "Speak now. ") +
      label.slice(0, 48),
  );
  if ($("talk")) $("talk").textContent = "Send now";
  if ($("record")) $("record").textContent = "Send now";
  const chunks = [];
  let buffered = 0, duration = 0,
    active = 0,
    quiet = 0,
    peak = 0,
    noise = 0.00015,
    started = false;
  frames = {
    finish,
    pushFrame(frame) {
      const dt = frame.length / rate;
      // Keep a rolling pre-roll so a delayed reply does not upload seconds of silence.
      if(!manual && !test && !started && chunks.length && buffered > rate*0.45){
        buffered -= chunks.shift().length;
      }
      buffered += frame.length;
      chunks.push(frame);
      duration += dt;
      let sum = 0;
      for (const x of frame) {
        sum += x * x;
        peak = Math.max(peak, Math.abs(x));
      }
      const rms = Math.sqrt(sum / frame.length);
      meter(rms);
      if (!started && rms < noise * 2) noise = 0.94 * noise + 0.06 * rms;
      const threshold = Math.max(0.000075, Math.min(0.008, noise * 2.6));
      if (rms > threshold) {
        active += dt;
        quiet = 0;
        if (!started && active >= 0.055) {
          started = true;
          mode("Hearing you");
          note(
            manual
              ? "Tap Send now when finished."
              : "Pause when you’re done, or tap Send now.",
          );
        }
      } else {
        quiet += dt;
        if (!started && quiet > 0.15) active = 0;
      }
      if (
        !manual &&
        started &&
        quiet >=
          (current()?.details?.ask === "verify" && active < 0.55 ? 0.38 : Number(localStorage.pauseMs || 520)/1000)
      )
        finish();
      else if (!manual && !started && duration > 8) finish();
      else if (duration > 22) finish();
    },
  };
  voiceTimer = setTimeout(() => {
    if (token === seq && frames) finish();
  }, 23500);
  async function finish() {
    if (token !== seq || !frames) return;
    frames = null;
    clearTimeout(voiceTimer);
    meter(0);
    if (test || !auto) release();
    else pauseInput();
    if (!chunks.length || peak < 0.000015) {
      recover(
        chunks.length
          ? nativeReady
            ? "No sound from this input. Click Find my mic and speak to select an active one."
            : "No input signal. Check Windows Sound → Input."
          : "No audio frames received. Reconnect the device.",
        test,
        false,
      );
      return;
    }
    if(!test && !manual && !started) return skipEmpty();
    if(!test) speechEnd=started ? performance.now()-quiet*1000 : null;
    // Keep a short trailing pad for recognition, drop excess endpoint silence.
    let trim = Math.max(0, quiet - 0.12) * rate;
    while (!manual && !test && chunks.length > 1 && chunks.at(-1).length <= trim)
      trim -= chunks.pop().length;
    const sample = prepareClip(chunks, rate);
    if (test) {
      if (lastSample) URL.revokeObjectURL(lastSample);
      lastSample = URL.createObjectURL(
        new Blob([sample], { type: "audio/wav" }),
      );
      $("monitor").src = lastSample;
      $("monitor").hidden = false;
    }
    if (test && useBrowser) {
      note("Replay your mic recording below.");
      return;
    }
    const start = performance.now();
    mode("Transcribing…");
    note("Audio captured. Recognizing your words…");
    request = new AbortController();
    voiceTimer = setTimeout(() => {
      if (token === seq) request?.abort();
    }, 15000);
    try {
      const r = await fetch(
        "/api/transcribe?hi=" +
          hi +
          "&local=" +
          (localStorage.relayLocal === "1"),
        {
          method: "POST",
          headers: { "Content-Type": "audio/wav" },
          body: sample,
          signal: request.signal,
        },
      );
      if (!r.ok) throw Error("Transcription unavailable");
      const result = await r.json();
      if (token !== seq) return;
      clearTimeout(voiceTimer);
      timing("mic", result.provider, start);
      if (test) {
        mode("Voice simulator");
        note(
          stats.mic +
            " • " +
            (result.text || "No clear words. Replay the clip below."),
        );
        return;
      }
      if (!hasWords(result.text)) return skipEmpty();
      retries = 0;
      $("msg").value = result.text;
      if (
        result.review ||
        (/^(?:two|2|दो)[.!। ]*$/i.test(result.text) &&
          current().details.ask !== "slot") ||
        /\bcancel\b|रद्द|कैंसिल/i.test(result.text)
      ) {
        speechEnd=null;
        reviewed = true;
        release();
        mode("Check transcript");
        note(hi ? "जवाब जाँचें और भेजें।" : "Check the transcript below. Correct any mistakes, then press Enter to continue.");
        $("msg").focus();
        return;
      }
      send(result.text, true);
    } catch (e) {
      if (token === seq)
        recover("Recognition unavailable. Check audio settings.", test, false);
    }
  }
}
function manualTurn() {
  if (busy || demo) return;
  if (frames) return frames.finish();
  silence();
  unlock();
  captureTurn(false, true);
}
function talk() {
  if (busy || demo) return;
  unlock();
  if (frames) return frames.finish();
  if (rec) {
    rec.stop();
    return;
  }
  listen();
}
async function startVoice() {
  if (!auto && !demo && ["Confirmed","Rescheduled"].includes(current().status)) {unlock();return replay();}
  if (auto || demo) {
    stop();
    render();
    return;
  }
  if (busy) return;
  unlock();
  stats = {};
  auto = true;
  render();
  retries = 0;
  if ((data.stt || data.offline) && !useBrowser && !nativeMode()) {
    const token = seq;
    mode("Opening mic…");
    note("Allow microphone access before the call starts.");
    try {
      if (!(await openMic(token))) return;
    } catch (e) {
      if (token === seq) recover(inputError(e), false, false);
      return;
    }
  }
  if (data.logs.some((l) => l.visit === id)) replay();
  else send("start");
}
function hasWords(text) {
  return (
    /[\p{L}\p{N}]/u.test(text || "") &&
    !/^(?:uh|um+|hmm|huh|\[silence\]|\[music\]|\[blank_audio\]|thanks for watching|thank you for watching|you|bye)[. !?।]*$/i.test(
      text.trim(),
    )
  );
}
function skipEmpty() {
  if (auto && retries++ < 1) return listen();
  recover(
    "No clear words. Your details are saved. Tap Speak to continue.",
    false,
    false,
  );
}
async function send(msg, spoken = false, resolve = null, after = null) {
  if (busy || (demo && !after)) return;
  if (!resolve && !hasWords(msg))
    return spoken ? skipEmpty() : note("Please enter a reply.");
  if (reviewed) {
    spoken = true;
    reviewed = false;
    unlock();
  }
  busy = true;
  silence();
  const token = seq;
  mode("Thinking…");
  note("Checking your reply…");
  const t = performance.now();
  if (!resolve && $("msg")) $("msg").value = msg === "start" ? "" : msg;
  try {
    const { result, visits, providers } = await api(
      "turn/" + id + "?compact=true",
      {
        msg: msg.trim(),
        hi,
        spoken,
        demo,
        resolve,
        event: crypto.randomUUID(),
      },
    );
    data.visits = visits;
    data.providers = providers;
    data.logs.push(result);
    const aloud = auto || spoken;
    if (
      (result.blocking_handoff ?? result.human_required) ||
      ["Confirmed", "Rescheduled", "Cancelled", "Retry", "Held"].includes(
        result.status,
      )
    ) {
      auto = false;
      release();
    }
    render();
    timing("logic", result.engine, t);
    if (token === seq && aloud)
      speak(result.reply, after || (auto ? listen : null));
    else if (!aloud && $("msg") && !resolve)
      $("msg").focus({ preventScroll: true });
  } catch (e) {
    trouble(e.message);
  } finally {
    busy = false;
  }
}
function demoCall() {
  if (busy || demo) return;
  const x = data.visits.find(
    (v) =>
      v.status === "Booked" &&
      !v.position &&
      !data.logs.some((l) => l.visit === v.id),
  );
  if (!x) return toast("Reset first for a fresh demo visit.");
  stop();
  unlock();
  demo = true;
  id = x.id;
  page = 0;
  render();
  const token = demoRun;
  let turns = hi
    ? ["start", "1", "वही समय", "मशीन खराब है", "मंदिर के पास", "हाँ"]
    : ["start", "1", "Same time", "It’s not working", "near City Mall", "yes"];
  function next() {
    if (token !== demoRun) return;
    const line = turns.shift();
    if (!line || current().thread) {
      stop();
      render();
      return;
    }
    const submit = () => send(line, true, null, next);
    if (line === "start") submit();
    else speak(line === "1" ? (hi ? "एक" : "One") : line, submit, true);
  }
  next();
}
async function checkVoice() {
  if (busy) return;
  stop();
  unlock();
  render();
  const checks = await api("health");
  $("jsonbox").innerHTML =
    `<div class=row><h2>Audio setup</h2><button onclick="$('jsonbox').close()">Done</button></div>
  <p>Check the microphone and hear your own recording before starting a visit.</p>
  <div id=winBox hidden><button class=green onclick="findMic()">Find my mic</button> <small>Compare input levels locally for 4 seconds</small><div id=probeResults></div><label class=setting>Call input<select id=checkSource onchange="chooseInput(this.value)"></select></label></div>
  <div id=deviceBlock><label class=setting>Browser microphone <select id=devices onchange="stop();localStorage.relayDevice=this.value"><option>System default</option></select></label>
  <label><input type=checkbox ${localStorage.relayRaw === "1" ? "checked" : ""} onchange="stop();localStorage.relayRaw=+this.checked"> Raw input for quiet microphones · use headphones</label></div>
  <label class=setting>Recognition <select id=recognition onchange="stop();useBrowser=this.value==='browser';localStorage.relayBrowser=+useBrowser;localStorage.relayLocal=+(this.value==='local');render()">
  <option value=auto>Automatic · configured cloud + local fallback</option><option value=local>Local · Vosk + optional Whisper</option><option value=browser>Browser recognition</option></select></label>
  <label class=setting>Pause before sending <select id=pauseSetting onchange="localStorage.pauseMs=this.value">
  ${[[520,"Quick · 0.52 s"],[760,"Balanced · 0.76 s"],[1250,"Long replies · 1.25 s"]].map(([n,t])=>`<option value="${n}" ${Number(localStorage.pauseMs||520)===n?"selected":""}>${t}</option>`).join("")}</select></label>
  <label class=setting>Assistant voice <select id=outputVoice onchange="localStorage.relayVoice=this.value"><option value=auto>Fast · device voice first</option><option value=cloud>Gnani · requires a key</option></select></label>
  <p><button onclick="stop();unlock();speak(hi?'क्या मेरी आवाज़ आ रही है?':'Hi, can you hear me clearly?',()=>note(stats.play||'Check audio output'))">Test speaker</button>
  <button class=green onclick="testMic()">Test mic</button> <button onclick="frames?.finish()">Send now</button></p>
  <meter id=meter min=0 max=1 value=0></meter>
  <p id=checkResult role=status>Tap Test mic, then say a sentence.</p><audio id=monitor controls hidden></audio>
  <details><summary>Provider status</summary>${Object.entries(checks)
    .map(
      ([name, x]) =>
        "<p><b>" +
        name +
        "</b> · " +
        (x.configured ? "Key loaded" : "No key") +
        " " +
        esc(
          Object.entries(x.checks)
            .map(([k, v]) => k + " " + v)
            .join(", "),
        ) +
        "</p>",
    )
    .join(
      "",
    )}<p>Vosk · ${data.offline ? "Model installed" : "Unavailable"}</p></details>`;
  $("outputVoice").value = localStorage.relayVoice || "auto";
  $("recognition").value = useBrowser
    ? "browser"
    : localStorage.relayLocal === "1"
      ? "local"
      : "auto";
  $("jsonbox").onclose = () => {
    stop();
    $("monitor")?.pause();
    if (lastSample) URL.revokeObjectURL(lastSample);
    render();
  };
  $("jsonbox").showModal();
  showInputs();
  devices().catch(() => {});
}
function testMic() {
  stop();
  unlock();
  if ($("monitor")) $("monitor").pause();
  if (useBrowser) {
    note(
      "This test checks recorded audio. Browser recognition runs in Call studio.",
    );
  }
  captureTurn(true);
}
async function closeQuestion(visit,key){
  if(busy || !confirm("Has the team answered this question?"))return;
  try{await api("questions/"+visit+"/"+key+"/resolve",{});await refresh()}
  catch(e){toast(e.message)}
}
function resolveCase(i, a) {
  if (a === "cancel" && !confirm("Has this cancellation been verified?"))
    return;
  id = i;
  send("operator", false, a);
}
async function resetAll() {
  if (
    !busy &&
    confirm(
      "Delete ALL mock customers and responses, including new entries, and restore the original demo? Archived documents and checkpoints are retained.",
    )
  ) {
    stop();
    try{await api("reset", {});}catch(e){toast(e.message);return;}
    samples.length=0;
    id = "V01";
    page = 0;
    await refresh();
  }
}
async function campaign() {
  if (busy) return;
  stop();
  busy = true;
  try {
    toast("Running scripted calls…");
    data = await api("campaign", {});
    page = 0;
    id = "V09";
    render();
    toast("10 mock calls processed");
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
  }
}
refresh()
  .then(loadInputs)
  .catch((e) => toast(e.message));

// PCM16 mono, at the AudioContext's 16 kHz sample rate.
function wav(chunks) {
  const size = chunks.reduce((n, x) => n + x.length * 2, 0);
  const b = new ArrayBuffer(44 + size),
    v = new DataView(b);
  function label(i, t) {
    for (let j = 0; j < t.length; j++) v.setUint8(i + j, t.charCodeAt(j));
  }
  label(0, "RIFF");
  v.setUint32(4, size + 36, true);
  label(8, "WAVEfmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);
  v.setUint16(22, 1, true);
  v.setUint32(24, 16000, true);
  v.setUint32(28, 32000, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  label(36, "data");
  v.setUint32(40, size, true);
  let i = 44;
  for (const chunk of chunks)
    for (let x of chunk) {
      v.setInt16(i, Math.max(-1, Math.min(1, x)) * 32767, true);
      i += 2;
    }
  return b;
}
