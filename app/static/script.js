let bootstrappedCurve = [];
let calibrationCache = {};
let lastModelResult = null;

let yieldChart, dfChart, modelChart, sensChart;
let infoModal;

const infoContent = {
  curve: {
    title: "Curve Bootstrapping (SOFR OIS)",
    body: `
            <p>Par SOFR OIS quotes \\((T, R_T)\\) are turned into discount factors \\(P(0,T)\\):</p>
            <ul>
                <li><strong>Deposits (short tenors):</strong> \\(P(0,T)=\\frac{1}{1+R_T\\,T}\\).</li>
                <li><strong>OIS par swap:</strong> payment spacing \\(\\Delta\\), payments \\(t_i=i\\Delta\\).
                    <br>Fixed leg PV \\(= R_T \\sum_{i=1}^{N} \\Delta\\,P(0,t_i)\\).
                    <br>Floating leg PV (par start) \\(\\approx 1 - P(0,T)\\).
                    <br>Solve last DF: \\(P(0,T)=\\dfrac{1 - R_T \\sum_{i=1}^{N-1} \\Delta\\,P(0,t_i)}{1 + R_T\\,\\Delta}\\).</li>
                <li>Between instruments we linearly interpolate \\(P(0,t)\\).</li>
                <li>Short-day tenors mapped as \\(T=\\text{days}/360\\) to avoid x=0.</li>
            </ul>
        `,
  },
  swap: {
    title: "Plain-Vanilla Swap Pricing (Deterministic Curve)",
    body: `
            <p>With discount factors \\(P(0,t)\\) and notional \\(N\\):</p>
            <ul>
                <li>Payment times \\(t_i\\); accrual \\(\\Delta = 1/\\text{frequency}\\).</li>
                <li>Fixed leg PV: \\(\\text{PV}_\\text{fix} = N\\,R_\\text{fix}\\,\\sum_i \\Delta\\,P(0,t_i)\\).</li>
                <li>Float leg PV (par start): \\(\\text{PV}_\\text{float} = N\\,(1 - P(0,T))\\).</li>
                <li>Payer swap PV: \\(\\text{PV} = \\text{PV}_\\text{float} - \\text{PV}_\\text{fix}\\); Receiver flips sign.</li>
                <li>Fair rate: \\(R^* = \\dfrac{1 - P(0,T)}{\\sum_i \\Delta\\,P(0,t_i)}\\).</li>
            </ul>
        `,
  },
  model: {
    title: "Model Calibration (Risk-Neutral) + Real-World Estimates",
    body: `
            <p><strong>Risk-neutral calibration</strong> (to SOFR OIS DFs): minimize squared error between model \\(P(0,T)\\) and market.</p>
            <ul>
                <li><strong>Vasicek:</strong> \\(dr = a(b-r)dt + \\sigma dW\\).
                    <br>\\(B(T)=\\frac{1-e^{-aT}}{a}\\); \\(A(T)=\\exp\\left((b-\\frac{\\sigma^2}{2a^2})(B(T)-T)-\\frac{\\sigma^2}{4a}B(T)^2\\right)\\).
                    <br>\\(P(0,T)=A(T)\\,e^{-B(T)r_0}\\).</li>
                <li><strong>CIR:</strong> \\(dr = a(b-r)dt + \\sigma\\sqrt{r}\\, dW\\).
                    <br>\\(\\gamma=\\sqrt{a^2+2\\sigma^2}\\); \\(B(T)=\\frac{2(e^{\\gamma T}-1)}{(\\gamma+a)(e^{\\gamma T}-1)+2\\gamma}\\);
                    <br>\\(A(T)=\\left(\\frac{2\\gamma e^{(a+\\gamma)T/2}}{(\\gamma+a)(e^{\\gamma T}-1)+2\\gamma}\\right)^{\\tfrac{2ab}{\\sigma^2}}\\);
                    <br>\\(P(0,T)=A(T)\\,e^{-B(T)r_0}\\).</li>
                <li><strong>Hull–White:</strong> \\(dr=(\\theta(t)-a r)dt+\\sigma dW\\); choose \\(\\theta(t)\\) to fit the initial curve so \\(P(0,T)\\) matches market; we reuse market DFs for pricing.</li>
            </ul>
            <p><strong>Real-world (P) estimates</strong> from historical daily SOFR (dt ≈ 1/252):</p>
            <ul>
                <li>Regression \\(\\Delta r_t \\approx \\alpha + \\beta r_t\\); \\(\\kappa=-\\beta/dt\\), \\(\\theta = \\alpha/(-\\beta)\\); \\(\\sigma\\) from residuals (scaled by \\(\\sqrt{r}\\) for CIR).</li>
            </ul>
        `,
  },
  modelCurve: {
    title: "Model vs Market Curves",
    body: `
            <p>Compare model-implied \\(P_{model}(0,T)\\) against market \\(P_{mkt}(0,T)\\):</p>
            <ul>
                <li>Use calibrated \\((a,b,\\sigma,r_0)\\) in closed-form bond pricing (Vasicek/CIR).</li>
                <li>Hull–White uses fitted \\(\\theta(t)\\) so \\(P_{HW}(0,T)\\approx P_{mkt}(0,T)\\).</li>
                <li>Chart highlights deviations and fit quality across maturities.</li>
            </ul>
        `,
  },
  sens: {
    title: "Sensitivities (Bump & Reprice)",
    body: `
            <p>Finite-difference deltas via bump-and-reprice:</p>
            <ul>
                <li><strong>Curve:</strong> shift zero rates by ±10 bps ⇒ adjust \\(P(0,T)\\) and reprice swap; report \\(\\Delta PV\\).</li>
                <li><strong>Model params (Vasicek/CIR):</strong> bump \\(a\\) and \\(\\sigma\\) up/down, rebuild \\(P(0,T)\\) via closed forms, reprice swap.</li>
                <li>Outputs approximate direction/sensitivity of swap PV to curve and model moves.</li>
            </ul>
        `,
  },
};

async function loadDefaultSOFRData() {
  try {
    const res = await fetch("/api/data/sofr_swap");
    const data = await res.json();
    if (res.ok && data.data) {
      const cleaned = data.data.map((d) => ({
        ...d,
        // keep short tenors visible (e.g., 1D ~ 0.0027 years) by rounding to 4 decimals
        maturity: Number(Number(d.maturity).toFixed(4)),
        rate: Number(Number(d.rate).toFixed(4)),
      }));
      document.getElementById("marketData").value = JSON.stringify(
        cleaned,
        null,
        2
      );
    }
  } catch (e) {
    console.error("Failed to load SOFR OIS data", e);
    document.getElementById("marketData").value = "";
  }
}

function parseMarketData() {
  const raw = document.getElementById("marketData").value.trim();
  if (!raw) {
    alert("Market data is empty");
    return null;
  }
  try {
    return JSON.parse(raw);
  } catch (e) {
    alert("Could not parse market data JSON");
    return null;
  }
}

function getSwapInputs() {
  return {
    notional: Number(document.getElementById("notional").value),
    maturity: Number(document.getElementById("maturity").value),
    fixed_rate: Number(document.getElementById("fixedRate").value),
    frequency: Number(document.getElementById("frequency").value),
  };
}

function showCurveMessage(text) {
  document.getElementById("curveMessage").innerText = text;
}

function formatPct(x) {
  return (100 * x).toFixed(3) + "%";
}

function renderCurveCharts(curve) {
  const sorted = [...curve].sort((a, b) => a.maturity - b.maturity);
  // Ensure we start from first real tenor, not t=0 placeholders; cap display at 50y.
  const filtered = sorted.filter((c) => c.maturity > 0 && c.maturity <= 50);
  if (!filtered.length) return;
  const maturities = filtered.map((c) => c.maturity);
  const zeros = filtered.map((c) => c.zero_rate);
  const dfs = filtered.map((c) => c.df);

  // Build a smoother line by interpolating extra points.
  const denseMats = [];
  const denseZeros = [];
  const denseDfs = [];
  const nPts = 120;
  const tMin = maturities[0];
  const tMax = Math.min(maturities[maturities.length - 1], 50);
  const interp = (xs, ys, x) => {
    for (let i = 1; i < xs.length; i++) {
      if (x <= xs[i]) {
        const t1 = xs[i - 1],
          t2 = xs[i],
          y1 = ys[i - 1],
          y2 = ys[i];
        const w = (x - t1) / (t2 - t1);
        return y1 * (1 - w) + y2 * w;
      }
    }
    return ys[ys.length - 1];
  };
  for (let i = 0; i < nPts; i++) {
    const t = tMin + (tMax - tMin) * (i / (nPts - 1));
    denseMats.push(t);
    denseZeros.push(interp(maturities, zeros, t));
    denseDfs.push(interp(maturities, dfs, t));
  }
  const xMax = denseMats[denseMats.length - 1];
  const denseZeroPoints = denseMats.map((t, i) => ({ x: t, y: denseZeros[i] }));
  const denseDfPoints = denseMats.map((t, i) => ({ x: t, y: denseDfs[i] }));
  const rawZeroPoints = maturities.map((t, i) => ({ x: t, y: zeros[i] }));
  const rawDfPoints = maturities.map((t, i) => ({ x: t, y: dfs[i] }));

  const ctxYield = document.getElementById("yieldChart");
  const ctxDf = document.getElementById("dfChart");

  if (yieldChart) yieldChart.destroy();
  if (dfChart) dfChart.destroy();

  yieldChart = new Chart(ctxYield, {
    type: "line",
    data: {
      datasets: [
        {
          label: "SOFR OIS Zero Rate",
          data: denseZeroPoints,
          borderColor: "#0d6efd",
          fill: false,
          tension: 0.35,
          pointRadius: 0,
          parsing: false,
        },
        {
          label: "Raw Points",
          data: rawZeroPoints,
          borderColor: "#adb5bd",
          borderDash: [4, 4],
          tension: 0,
          pointRadius: 3,
          fill: false,
          parsing: false,
          showLine: false,
        },
      ],
    },
    options: {
      scales: {
        x: {
          type: "linear",
          min: tMin,
          max: xMax,
          title: { display: true, text: "Maturity (years)" },
          ticks: {
            callback: (v) =>
              v < 1 ? Number(v).toFixed(3) : Number(v).toFixed(1),
          },
        },
        y: {
          title: { display: true, text: "Zero Rate (decimal)" },
          ticks: { callback: (v) => (100 * v).toFixed(2) + "%" },
        },
      },
      plugins: { legend: { display: true } },
    },
  });

  dfChart = new Chart(ctxDf, {
    type: "line",
    data: {
      datasets: [
        {
          label: "SOFR OIS Discount Factor",
          data: denseDfPoints,
          borderColor: "#20c997",
          fill: false,
          tension: 0.35,
          pointRadius: 0,
          parsing: false,
        },
        {
          label: "Raw Points",
          data: rawDfPoints,
          borderColor: "#adb5bd",
          borderDash: [4, 4],
          tension: 0,
          pointRadius: 3,
          fill: false,
          parsing: false,
          showLine: false,
        },
      ],
    },
    options: {
      scales: {
        x: {
          type: "linear",
          min: tMin,
          max: xMax,
          title: { display: true, text: "Maturity (years)" },
          ticks: {
            callback: (v) =>
              v < 1 ? Number(v).toFixed(3) : Number(v).toFixed(1),
          },
        },
        y: {
          min: 0,
          max: 1,
          title: { display: true, text: "Discount Factor" },
        },
      },
      plugins: { legend: { display: true } },
    },
  });
}

function renderModelChart(marketCurve, modelCurve, label) {
  const ctx = document.getElementById("modelChart");
  if (modelChart) modelChart.destroy();
  const cappedMarket = marketCurve.filter((c) => c.maturity <= 50);
  const cappedModel = modelCurve.filter((c) => c.maturity <= 50);
  let maxMat = Math.max(...cappedMarket.map((c) => c.maturity));
  maxMat = Math.min(maxMat, 50);
  const marketPoints = cappedMarket.map((c) => ({ x: c.maturity, y: c.df }));
  const modelPoints = cappedModel.map((c) => ({ x: c.maturity, y: c.df }));
  modelChart = new Chart(ctx, {
    type: "line",
    data: {
      datasets: [
        {
          label: "Market DF (SOFR OIS)",
          data: marketPoints,
          borderColor: "#6c757d",
          tension: 0.2,
          pointRadius: 3,
          parsing: false,
        },
        {
          label: label,
          data: modelPoints,
          borderColor: "#fd7e14",
          tension: 0.2,
          pointRadius: 2,
          parsing: false,
        },
      ],
    },
    options: {
      scales: {
        x: {
          type: "linear",
          min: 0,
          title: { display: true, text: "Maturity (years)" },
          ticks: {
            callback: (v) =>
              v < 1 ? Number(v).toFixed(3) : Number(v).toFixed(1),
          },
          max: maxMat,
          suggestedMax: maxMat,
        },
        y: {
          min: 0,
          max: 1,
          title: { display: true, text: "Discount Factor" },
        },
      },
      plugins: { legend: { display: true } },
    },
  });
}

function renderSensitivities(sensitivities) {
  const ctx = document.getElementById("sensChart");
  const labels = ["Curve +10bps", "Curve -10bps", "Param Up", "Param Down"];
  const data = [
    sensitivities.curve_up_10bps || 0,
    sensitivities.curve_down_10bps || 0,
    sensitivities.param_up || 0,
    sensitivities.param_down || 0,
  ];
  if (sensChart) sensChart.destroy();
  sensChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "PV Change",
          data,
          backgroundColor: ["#0d6efd", "#0d6efd80", "#dc3545", "#dc354580"],
        },
      ],
    },
    options: { scales: { y: { ticks: { callback: (v) => v.toFixed(0) } } } },
  });
  const table = `
        <table class="table table-sm table-bordered mb-0">
            <tr><th>Curve +10bps</th><td>${data[0].toFixed(2)}</td></tr>
            <tr><th>Curve -10bps</th><td>${data[1].toFixed(2)}</td></tr>
            <tr><th>Param Up</th><td>${data[2].toFixed(2)}</td></tr>
            <tr><th>Param Down</th><td>${data[3].toFixed(2)}</td></tr>
        </table>`;
  document.getElementById("sensTable").innerHTML = table;
}

async function bootstrapCurve() {
  const marketData = parseMarketData();
  if (!marketData) return;
  const res = await fetch("/api/curve/bootstrap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ market_data: marketData }),
  });
  const data = await res.json();
  if (!res.ok) {
    showCurveMessage(data.error || "Bootstrap failed");
    return;
  }
  bootstrappedCurve = data.curve;
  showCurveMessage(`Bootstrapped ${bootstrappedCurve.length} points`);
  renderCurveCharts(bootstrappedCurve);
}

async function priceWithCurve() {
  if (!bootstrappedCurve.length) {
    alert("Bootstrap the curve first.");
    return;
  }

  const swap = getSwapInputs();
  console.log("Swap inputs:", swap);

  // Price both payer and receiver swaps
  const payerSwap = { ...swap, payer: true };
  const receiverSwap = { ...swap, payer: false };

  try {
    const [payerRes, receiverRes] = await Promise.all([
      fetch("/api/swap/price_curve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ curve: bootstrappedCurve, swap: payerSwap }),
      }),
      fetch("/api/swap/price_curve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ curve: bootstrappedCurve, swap: receiverSwap }),
      }),
    ]);

    const payerData = await payerRes.json();
    const receiverData = await receiverRes.json();

    console.log("Payer response:", payerRes.ok, payerData);
    console.log("Receiver response:", receiverRes.ok, receiverData);

    if (!payerRes.ok || !receiverRes.ok) {
      document.getElementById(
        "curvePriceResult"
      ).innerHTML = `<div class="alert alert-danger">${
        payerData.error || receiverData.error || "Pricing error"
      }</div>`;
      return;
    }

    // Format the results in a nice table
    const resultHTML = `
        <div class="pricing-results">
            <div class="row g-3">
                <div class="col-md-6">
                    <div class="result-card payer-card">
                        <div class="result-header">📤 Payer Swap</div>
                        <div class="result-subtitle">Pay Fixed / Receive Floating</div>
                        <div class="result-value">$${payerData.pv.toLocaleString(
                          "en-US",
                          { minimumFractionDigits: 2, maximumFractionDigits: 2 }
                        )}</div>
                        <div class="result-detail">Fair Rate: ${formatPct(
                          payerData.fair_rate
                        )}</div>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="result-card receiver-card">
                        <div class="result-header">📥 Receiver Swap</div>
                        <div class="result-subtitle">Receive Fixed / Pay Floating</div>
                        <div class="result-value">$${receiverData.pv.toLocaleString(
                          "en-US",
                          { minimumFractionDigits: 2, maximumFractionDigits: 2 }
                        )}</div>
                        <div class="result-detail">Fair Rate: ${formatPct(
                          receiverData.fair_rate
                        )}</div>
                    </div>
                </div>
            </div>
        </div>
    `;

    document.getElementById("curvePriceResult").innerHTML = resultHTML;
  } catch (error) {
    console.error("Error pricing swap:", error);
    document.getElementById(
      "curvePriceResult"
    ).innerHTML = `<div class="alert alert-danger">Error: ${error.message}</div>`;
  }
}

async function calibrateSelected() {
  if (!bootstrappedCurve.length) {
    alert("Bootstrap the curve first.");
    return;
  }
  const models = [];
  if (document.getElementById("vasicekCheck").checked) models.push("vasicek");
  if (document.getElementById("cirCheck").checked) models.push("cir");
  if (document.getElementById("hwCheck").checked) models.push("hullwhite");
  if (!models.length) return;
  document.getElementById("calibrationResult").innerText = "Calibrating...";
  const results = [];
  for (const m of models) {
    const res = await fetch(`/api/calibrate/${m}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ curve: bootstrappedCurve }),
    });
    const data = await res.json();
    if (res.ok) {
      calibrationCache[m] = data;
      const rn = `${m.toUpperCase()} RN: a=${data.a.toFixed(3)} b=${
        data.b ? data.b.toFixed(3) : "n/a"
      } sigma=${data.sigma.toFixed(3)}`;
      const rw = data.real_world
        ? ` RW (SOFR history): a=${(data.real_world.a_rw || 0).toFixed(3)} b=${(
            data.real_world.b_rw || 0
          ).toFixed(3)} sigma=${(data.real_world.sigma_rw || 0).toFixed(3)}`
        : "";
      results.push(rn + rw);
    }
  }
  document.getElementById("calibrationResult").innerText = results.join(" | ");
}

async function priceWithModel(triggeredBySens = false) {
  if (!bootstrappedCurve.length) {
    alert("Bootstrap the curve first.");
    return;
  }
  const model = document.getElementById("modelSelect").value;
  const swap = getSwapInputs();
  const res = await fetch("/api/swap/price_model", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model, curve: bootstrappedCurve, swap }),
  });
  const data = await res.json();
  if (!res.ok) {
    document.getElementById("modelPriceResult").innerText =
      data.error || "Model pricing error";
    return;
  }
  lastModelResult = data;
  calibrationCache[model] = data.calibration;
  document.getElementById(
    "modelPriceResult"
  ).innerText = `Model PV: ${data.model_price.pv.toFixed(
    2
  )} | Curve PV: ${data.deterministic_price.pv.toFixed(
    2
  )} | Diff=${data.pv_difference.toFixed(2)}`;
  if (data.calibration && data.calibration.dfs) {
    renderModelChart(
      bootstrappedCurve,
      data.calibration.dfs,
      `${model.toUpperCase()} DF`
    );
  }
  if (data.calibration && data.calibration.real_world) {
    const rw = data.calibration.real_world;
    document.getElementById(
      "calibrationResult"
    ).innerText = `${model.toUpperCase()} (real-world SOFR): a=${(
      rw.a_rw || 0
    ).toFixed(3)} b=${(rw.b_rw || 0).toFixed(3)} sigma=${(
      rw.sigma_rw || 0
    ).toFixed(3)}`;
  }
  if (!triggeredBySens && data.sensitivities) {
    renderSensitivities(data.sensitivities);
  }
}

async function computeSensitivities() {
  // Reuse price_with_model endpoint which already returns bumps.
  await priceWithModel(true);
  if (lastModelResult && lastModelResult.sensitivities) {
    renderSensitivities(lastModelResult.sensitivities);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadDefaultSOFRData().then(() => {
    if (document.getElementById("marketData").value.trim()) {
      bootstrapCurve();
    }
  });
  // Info modal setup
  const modalEl = document.getElementById("infoModal");
  infoModal = new bootstrap.Modal(modalEl);
  const setInfo = (key) => {
    const item = infoContent[key];
    if (!item) return;
    document.getElementById("infoModalTitle").innerText = item.title;
    document.getElementById("infoModalBody").innerHTML = item.body;
    infoModal.show();
    if (window.MathJax && MathJax.typesetPromise) {
      MathJax.typesetPromise([document.getElementById("infoModalBody")]);
    }
  };
  document
    .getElementById("infoCurveBtn")
    .addEventListener("click", () => setInfo("curve"));
  document
    .getElementById("infoSwapBtn")
    .addEventListener("click", () => setInfo("swap"));
  document
    .getElementById("infoModelBtn")
    .addEventListener("click", () => setInfo("model"));
  document
    .getElementById("infoModelCurveBtn")
    .addEventListener("click", () => setInfo("modelCurve"));
  document
    .getElementById("infoSensBtn")
    .addEventListener("click", () => setInfo("sens"));

  document
    .getElementById("bootstrapBtn")
    .addEventListener("click", bootstrapCurve);
  document
    .getElementById("priceCurveBtn")
    .addEventListener("click", priceWithCurve);
  document
    .getElementById("calibrateBtn")
    .addEventListener("click", calibrateSelected);
  document
    .getElementById("priceModelBtn")
    .addEventListener("click", () => priceWithModel(false));
  document
    .getElementById("sensBtn")
    .addEventListener("click", computeSensitivities);
});
