let isContinuousEnabled = false;
let isBusy = false;
let frameTimer = null;

function mapMatrixIcon(risk) {
  if (risk === "low") return "✓ (Baixo Risco)";
  if (risk === "medium") return "! (Medio Risco)";
  if (risk === "high") return "X piscando (Alto Risco)";
  if (risk === "aguardando") return "■ ■ ■ (Aguardando)";
  return "? (Erro)";
}

function stopCameraPolling() {
  if (frameTimer !== null) {
    clearTimeout(frameTimer);
    frameTimer = null;
  }
}

function scheduleNextFrame() {
  if (isBusy || frameTimer !== null) return;
  frameTimer = setTimeout(() => {
    frameTimer = null;
    if (isBusy) return;
    const loader = new Image();
    loader.onload = () => {
      if (!isBusy) {
        document.getElementById("livePreview").src = loader.src;
        scheduleNextFrame();
      }
    };
    loader.onerror = () => {
      if (!isBusy) {
        frameTimer = setTimeout(() => {
          frameTimer = null;
          scheduleNextFrame();
        }, 800);
      }
    };
    loader.src = "/snapshot?t=" + Date.now();
  }, 150);
}

function renderContinuousButton(enabled) {
  isContinuousEnabled = !!enabled;
  const btn = document.getElementById("btnContinuous");
  const label = document.getElementById("contVal");
  if (isContinuousEnabled) {
    btn.textContent = "Classificacao Continua: ATIVADA";
    btn.className = "toggle-on";
    label.textContent = "ATIVADA";
  } else {
    btn.textContent = "Classificacao Continua: DESATIVADA";
    btn.className = "toggle-off";
    label.textContent = "DESATIVADA";
  }
}

function renderStatus(data) {
  const wasBusy = isBusy;
  isBusy = !!data.busy;

  if (isBusy) {
    stopCameraPolling();
  } else if (wasBusy || frameTimer === null) {
    scheduleNextFrame();
  }

  const badge = document.getElementById("riskBadge");
  const risk = (data.risk || "aguardando").toLowerCase();
  badge.textContent = isBusy ? "PROCESSANDO..." : risk.toUpperCase();
  badge.className = "badge " + (["low", "medium", "high"].includes(risk) ? risk : "other");

  document.getElementById("reasonBox").textContent = data.reason || "--";
  document.getElementById("detectedVal").textContent = data.breeding_site_detected ? "SIM" : "NAO";
  document.getElementById("matrixVal").textContent = isBusy
    ? "■ ■ ■ (Processando)"
    : mapMatrixIcon(risk);
  document.getElementById("latencyVal").textContent = data.latency_ms
    ? data.latency_ms + " ms"
    : "--";
  document.getElementById("sourceVal").textContent = data.source || "--";
  document.getElementById("timeVal").textContent = data.timestamp || "--";
  document.getElementById("btnAnalyze").disabled = isBusy;

  if (typeof data.continuous_enabled === "boolean") {
    renderContinuousButton(data.continuous_enabled);
  }
}

async function pollStatus() {
  try {
    const res = await fetch("/api/status");
    if (res.ok) {
      renderStatus(await res.json());
    }
  } catch (_) {}
}

function buildTelemetryPayload() {
  const tVal = document.getElementById("tempInput").value;
  const hVal = document.getElementById("humInput").value;
  const payload = {};
  if (tVal !== "") payload.temp_c = parseFloat(tVal);
  if (hVal !== "") payload.humidity_pct = parseFloat(hVal);
  return payload;
}

async function toggleContinuous() {
  const btn = document.getElementById("btnContinuous");
  btn.disabled = true;
  try {
    const res = await fetch("/api/continuous", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: !isContinuousEnabled }),
    });
    const data = await res.json();
    renderContinuousButton(data.continuous_enabled);
    document.getElementById("statusMsg").textContent = data.continuous_enabled
      ? "Classificacao continua ativada."
      : "Classificacao continua desativada (modo manual).";
  } catch (_) {
    document.getElementById("statusMsg").textContent = "Falha ao alterar modo continuo.";
  } finally {
    btn.disabled = false;
  }
}

async function analyzeCamera() {
  isBusy = true;
  stopCameraPolling();
  const btn = document.getElementById("btnAnalyze");
  btn.disabled = true;
  document.getElementById("statusMsg").textContent =
    "Captura pausada. Processando imagem no Qwen3.5-0.8B...";
  try {
    const res = await fetch("/classify-camera", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildTelemetryPayload()),
    });
    renderStatus(await res.json());
    document.getElementById("statusMsg").textContent =
      "Analise concluida. Captura da camera retomada.";
  } catch (e) {
    isBusy = false;
    scheduleNextFrame();
    document.getElementById("statusMsg").textContent = "Erro na analise: " + e;
  } finally {
    btn.disabled = false;
  }
}

function analyzeUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    isBusy = true;
    stopCameraPolling();
    const payload = buildTelemetryPayload();
    payload.image_base64 = reader.result.split(",")[1];
    document.getElementById("btnAnalyze").disabled = true;
    document.getElementById("statusMsg").textContent =
      "Captura pausada. Analisando imagem enviada...";
    try {
      const res = await fetch("/classify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      renderStatus(await res.json());
      document.getElementById("statusMsg").textContent =
        "Analise concluida. Captura da camera retomada.";
    } catch (e) {
      isBusy = false;
      scheduleNextFrame();
      document.getElementById("statusMsg").textContent = "Erro no envio: " + e;
    } finally {
      document.getElementById("btnAnalyze").disabled = false;
      event.target.value = "";
    }
  };
  reader.readAsDataURL(file);
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("btnAnalyze").addEventListener("click", analyzeCamera);
  document.getElementById("btnContinuous").addEventListener("click", toggleContinuous);
  document.getElementById("fileInput").addEventListener("change", analyzeUpload);
  pollStatus();
  setInterval(pollStatus, 2500);
  scheduleNextFrame();
});
