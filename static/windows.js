// This path is available only from START_WINDOWS.bat on this computer.
let inputs = [],
  nativeReady = false,
  nativeSocket = null,
  probe = null;
const winSelected = () =>
  inputs.find(
    (d) =>
      d.index === Number(localStorage.winInput) &&
      localStorage.winInput != null,
  ) || inputs[0];
function nativeMode() {
  return nativeReady && localStorage.audioPath !== "browser" && !useBrowser;
}
function stopWindows() {
  for (const socket of [probe, nativeSocket])
    if (socket) {
      socket.onmessage = null;
      socket.close();
    }
  nativeSocket = probe = null;
}
function chooseInput(value) {
  stop();
  useBrowser = false;
  localStorage.relayBrowser = "0";
  if (value === "browser") localStorage.audioPath = "browser";
  else {
    localStorage.audioPath = "native";
    localStorage.winInput = value;
  }
  render();
  if ($("jsonbox").open) {
    $("recognition").value = localStorage.relayLocal === "1" ? "local" : "auto";
    showInputs();
  }
}
function optionsHTML() {
  return (
    inputs
      .map(
        (d) =>
          '<option value="' +
          d.index +
          '">' +
          esc(d.label) +
          " · " +
          esc(d.api) +
          "</option>",
      )
      .join("") + '<option value="browser">Chrome / browser input</option>'
  );
}
function showInputs() {
  for (const key of ["winSource", "checkSource"]) {
    const picker = $(key);
    if (!picker) continue;
    picker.innerHTML = optionsHTML();
    picker.value = nativeMode() ? String(winSelected().index) : "browser";
  }
  if ($("deviceBlock")) $("deviceBlock").hidden = nativeMode();
  if ($("winBox")) $("winBox").hidden = !nativeReady;
  if ($("micChoice")) $("micChoice").hidden = !nativeReady;
  if ($("findMic")) $("findMic").hidden = !nativeReady;
  if ($("pathName"))
    $("pathName").textContent = nativeMode() ? "Windows mic" : "Browser mic";
}
async function loadInputs() {
  try {
    const r = await api("inputs");
    inputs = r.devices;
    nativeReady = !!inputs.length;
    showInputs();
    if (r.enabled && !nativeReady)
      note(
        r.error ||
          "Windows found no microphone. Check the hardware mute key and Windows input settings.",
      );
  } catch {
    showInputs();
  }
}
function windowsConnection() {
  return new WebSocket("ws://" + location.host + "/api/windows-audio");
}
function nativeCapture(token) {
  const selected = winSelected();
  if (
    nativeSocket?.readyState === WebSocket.OPEN &&
    nativeSocket.device?.index === selected.index
  ) {
    nativeSocket.turnToken = token;
    nativeSocket.send("resume");
    return Promise.resolve(nativeSocket.device);
  }
  stopWindows();
  const socket = (nativeSocket = windowsConnection());
  socket.turnToken = token;
  socket.binaryType = "arraybuffer";
  return new Promise((resolve, reject) => {
    let opened = false;
    const timeout = setTimeout(() => {
      if (!opened) {
        socket.close();
        reject(Error("Input timed out. Try another device."));
      }
    }, 5500);
    socket.onopen = () =>
      socket.send(
        JSON.stringify({
          action: "capture",
          index: selected.index,
          persistent: auto,
        }),
      );
    socket.onmessage = (e) => {
      if (socket.turnToken !== seq || socket !== nativeSocket) return;
      if (typeof e.data === "string") {
        const msg = JSON.parse(e.data);
        if (msg.ready) {
          opened = true;
          clearTimeout(timeout);
          socket.device = msg.ready;
          resolve(msg.ready);
        }
      } else frames?.pushFrame(new Float32Array(e.data));
    };
    socket.onclose = () => {
      clearTimeout(timeout);
      if (!opened) {
        if (token !== seq) resolve(null);
        else
          reject(
            Error(
              "Cannot open this input. Select a different device or check Windows desktop microphone access.",
            ),
          );
      } else if (socket.turnToken === seq && socket === nativeSocket && frames)
        frames.finish();
    };
  });
}
async function findMic() {
  if (busy || !nativeReady) return;
  if (!$("jsonbox").open) await checkVoice();
  stop();
  $("monitor")?.pause();
  const box = $("probeResults");
  box.innerHTML = "";
  const socket = (probe = windowsConnection());
  note("Opening Windows inputs…");
  let rows = [],
    scores = {};
  socket.onopen = () => socket.send(JSON.stringify({ action: "scan" }));
  socket.onmessage = (e) => {
    if (probe !== socket) return;
    const m = JSON.parse(e.data);
    if (m.opened) {
      rows = m.opened;
      note("Speak for four seconds. Say “My washing machine is leaking.”");
      box.innerHTML = rows
        .map(
          (d) =>
            '<div class="micResult"><span>' +
            esc(d.label) +
            '</span><meter min="0" max="100" id="bar' +
            d.index +
            '"></meter><small id="db' +
            d.index +
            '">Waiting</small></div>',
        )
        .join("");
      rows.forEach((d) => (scores[d.index] = []));
    }
    if (m.levels) {
      for (const d of rows) {
        const x = m.levels[d.index] || 0;
        scores[d.index].push(x);
        const db = Math.round(20 * Math.log10(Math.max(x, 1e-6)));
        $("bar" + d.index).value = Math.max(0, Math.min(100, (db + 90) * 1.3));
        $("db" + d.index).textContent = x > 0 ? db + " dBFS" : "Silent";
      }
    }
    if (m.done) {
      probe = null;
      const ranked = rows
        .map((d) => {
          const a = scores[d.index].sort((a, b) => a - b),
            peak = a.at(-3) || 0,
            base = a[5] || 0;
          $("bar" + d.index).value = Math.max(
            0,
            Math.min(100, (20 * Math.log10(peak + 1e-8) + 90) * 1.3),
          );
          $("db" + d.index).textContent =
            peak > 0.00001
              ? Math.round(20 * Math.log10(peak)) + " dBFS"
              : "Silent";
          return {
            d,
            weight: peak > Math.max(0.000035, base * 1.4) ? peak - base : 0,
          };
        })
        .sort((a, b) => b.weight - a.weight);
      if (!ranked[0]?.weight)
        return note(
          "No changing signal. Check the hardware mic mute key and Windows Settings → System → Sound → Input. Try a USB headset or another input below.",
        );
      const d = ranked[0].d;
      chooseInput(String(d.index));
      note(
        "Selected " +
          d.label +
          ". Tap Test mic, speak again and play the clip back to verify.",
      );
    }
  };
  socket.onclose = () => {
    if (probe === socket) {
      probe = null;
      note(
        "Windows could not open the input. Enable desktop microphone access or select another input.",
      );
    }
  };
}
window.addEventListener("pagehide", stopWindows);

window.addEventListener("pagehide", stopWindows);
