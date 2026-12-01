const categoryColors = {
  "Makan & Minum": "#3B82F6",
  "Transportasi": "#F59E0B",
  "Belanja": "#10B981",
  "Tagihan": "#8B5CF6",
  "Lainnya": "#94A3B8"
};

const categoryIcons = {
  "Makan & Minum": "🍴",
  "Transportasi": "🚆",
  "Belanja": "🛍️",
  "Tagihan": "🧾",
  "Lainnya": "📦",
  "Pemasukan": "💼"
};

let barChartInstance = null;
let donutChartInstance = null;
let toastTimer = null;

function showToast(message) {
  let toast = document.getElementById("appToast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "appToast";
    toast.className = "toast";
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2200);
}

function formatRupiah(num) {
  return "Rp " + Number(num).toLocaleString("id-ID");
}

async function loadDashboard(keyword = "") {
  let data;
  try {
    const res = await fetch(`/api/dashboard?q=${encodeURIComponent(keyword)}`);
    if (!res.ok) throw new Error("Gagal memuat data dashboard");
    data = await res.json();
  } catch (error) {
    showToast("Dashboard belum bisa dimuat. Pastikan server Flask aktif.");
    return;
  }

  document.getElementById("totalIncomeEl").textContent = formatRupiah(data.summary.total_income);
  document.getElementById("totalExpenseEl").textContent = formatRupiah(data.summary.total_expense);
  document.getElementById("balanceEl").textContent = formatRupiah(data.summary.balance);
  document.getElementById("donutTotalLabel").textContent = formatRupiah(data.summary.total_expense);
  const hasExpenseData = data.summary.predicted_expense !== null;
  document.getElementById("predictedExpenseEl").textContent = hasExpenseData
    ? formatRupiah(data.summary.predicted_expense)
    : "Belum ada data";
  document.getElementById("predictedExpenseHint").textContent = hasExpenseData
    ? "proyeksi dari rata-rata harian bulan ini"
    : "menunggu data pengeluaran bulan ini";

  renderBarChart(data.monthly_history);
  renderDonutChart(data.category_totals, data.summary.total_expense);
  renderTransactions(data.transactions, keyword);
  renderGoals(data.goals);
}

function renderBarChart(history) {
  const canvas = document.getElementById("financeBarChart");
  if (!canvas || typeof Chart === "undefined") return;
  const ctx = canvas.getContext("2d");
  if (barChartInstance) barChartInstance.destroy();

  barChartInstance = new Chart(ctx, {
    type: "bar",
    data: {
      labels: history.labels,
      datasets: [
        {
          label: "Pemasukan",
          data: history.income,
          backgroundColor: "#3B82F6",
          borderRadius: 6,
          barPercentage: 0.65
        },
        {
          label: "Pengeluaran",
          data: history.expense,
          backgroundColor: "#FBBF24",
          borderRadius: 6,
          barPercentage: 0.65
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: {
          beginAtZero: true,
          grid: { color: "#F1F5F9" },
          ticks: { callback: (val) => val / 1000000 + "jt", font: { size: 11 } }
        },
        x: { grid: { display: false } }
      }
    }
  });
}

function renderDonutChart(categoryTotals, totalExpense) {
  const categories = Object.keys(categoryColors);
  const values = categories.map((c) => categoryTotals[c] || 0);
  const colors = categories.map((c) => categoryColors[c]);

  const canvas = document.getElementById("expenseDonutChart");
  if (!canvas || typeof Chart === "undefined") {
    return;
  }
  const ctx = canvas.getContext("2d");
  if (donutChartInstance) donutChartInstance.destroy();

  donutChartInstance = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: categories,
      datasets: [{ data: values, backgroundColor: colors, borderWidth: 2, borderColor: "#FFFFFF", cutout: "68%" }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } }
    }
  });

  const listEl = document.getElementById("categoryBreakdownList");
  listEl.innerHTML = categories
    .map((cat) => {
      const pct = totalExpense > 0 ? Math.round(((categoryTotals[cat] || 0) / totalExpense) * 100) : 0;
      return `
        <li class="flex items-center justify-between">
          <span class="flex items-center gap-2 text-slate-600 font-medium">
            <i class="w-2.5 h-2.5 rounded-full inline-block" style="background:${categoryColors[cat]}"></i>
            ${cat}
          </span>
          <span class="font-bold text-slate-800">${pct}%</span>
        </li>
      `;
    })
    .join("");
}

function renderTransactions(transactions, keyword = "") {
  const listEl = document.getElementById("transactionList");
  if (!transactions.length) {
    const message = keyword
      ? "Tidak ada transaksi yang cocok."
      : "Belum ada transaksi. Catat transaksi pertamamu!";
    listEl.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">${message}</p>`;
    return;
  }

  listEl.innerHTML = transactions
    .map((t) => {
      const isIncome = t.type === "income";
      const icon = categoryIcons[t.category] || "💳";
      const transactionDate = new Date(`${t.date}T00:00:00`);
      const formattedDate = Number.isNaN(transactionDate.getTime())
        ? t.date
        : new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric" }).format(transactionDate);
      return `
        <div class="py-3 flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="w-10 h-10 rounded-xl ${isIncome ? "bg-emerald-50" : "bg-amber-50"} flex items-center justify-center text-base shrink-0">
              ${icon}
            </div>
            <div class="min-w-0">
              <p class="text-xs font-bold text-slate-800 truncate">${t.title}</p>
              <p class="text-[11px] text-slate-400 truncate">${formattedDate} • ${t.category}</p>
            </div>
          </div>
          <span class="text-xs font-extrabold ${isIncome ? "text-emerald-600" : "text-rose-500"} shrink-0">
            ${isIncome ? "+" : "-"} ${formatRupiah(t.amount)}
          </span>
        </div>
      `;
    })
    .join("");
}

function renderGoals(goals) {
  const container = document.getElementById("goalsContainer");
  if (!goals.length) {
    container.innerHTML = `<p class="text-xs text-slate-400 py-6 text-center">Belum ada tujuan. Tambahkan tujuan finansial pertamamu!</p>`;
    return;
  }
  container.innerHTML = goals
    .map((g) => {
      const pct = Math.min(100, Math.round((g.current_amount / g.target_amount) * 100));
      return `
        <div class="border border-slate-100 bg-slate-50/60 rounded-2xl p-3.5">
          <div class="flex items-center justify-between mb-2">
            <div class="flex items-center gap-3">
              <div class="w-11 h-11 rounded-xl bg-white border border-slate-200/70 flex items-center justify-center text-xl">
                ${g.icon || "🎯"}
              </div>
              <div>
                <p class="text-xs font-bold text-slate-800">${g.name}</p>
                <p class="text-[11px] text-slate-500 mt-0.5">
                  <strong class="text-slate-700">${formatRupiah(g.current_amount)}</strong> / ${formatRupiah(g.target_amount)}
                </p>
              </div>
            </div>
            <div class="text-right">
              <span class="text-xs font-extrabold text-blue-600">${pct}%</span>
              <button onclick="addGoalSaving(${g.id})" class="block text-[10px] text-emerald-600 font-semibold hover:underline mt-0.5">
                + Nabung 250rb
              </button>
            </div>
          </div>
          <div class="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
            <div class="h-full bg-blue-600 rounded-full transition-all duration-300" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function openTxModal() {
  const modal = document.getElementById("txModal");
  modal.classList.remove("hidden");
  modal.classList.add("flex");
}
function closeTxModal() {
  const modal = document.getElementById("txModal");
  modal.classList.remove("flex");
  modal.classList.add("hidden");
}
function openGoalModal() {
  const modal = document.getElementById("goalModal");
  modal.classList.remove("hidden");
  modal.classList.add("flex");
}
function closeGoalModal() {
  const modal = document.getElementById("goalModal");
  modal.classList.remove("flex");
  modal.classList.add("hidden");
}

document.getElementById("txForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await fetch("/api/transactions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("txTitle").value,
        type: document.getElementById("txType").value,
        category: document.getElementById("txCategory").value,
        amount: Number(document.getElementById("txAmount").value),
        date: document.getElementById("txDate").value
      })
    });
    if (!res.ok) throw new Error("Gagal menyimpan transaksi");
  } catch (error) {
    showToast("Transaksi gagal disimpan.");
    return;
  }
  e.target.reset();
  closeTxModal();
  showToast("Transaksi berhasil disimpan.");
  await loadDashboard();
});

document.getElementById("goalForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await fetch("/api/goals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("goalName").value,
        current_amount: Number(document.getElementById("goalCurrent").value),
        target_amount: Number(document.getElementById("goalTarget").value)
      })
    });
    if (!res.ok) throw new Error("Gagal menyimpan tujuan");
  } catch (error) {
    showToast("Tujuan finansial gagal disimpan.");
    return;
  }
  e.target.reset();
  closeGoalModal();
  showToast("Tujuan finansial berhasil dibuat.");
  await loadDashboard();
});

async function addGoalSaving(goalId) {
  try {
    const res = await fetch(`/api/goals/${goalId}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ amount: 250000 })
    });
    if (!res.ok) throw new Error("Gagal menambah tabungan");
  } catch (error) {
    showToast("Tabungan gagal ditambahkan.");
    return;
  }
  showToast("Berhasil menabung Rp 250.000.");
  await loadDashboard();
}

document.getElementById("searchInput").addEventListener("input", (e) => {
  loadDashboard(e.target.value);
});

document.getElementById("aiChatForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const inputEl = document.getElementById("aiInput");
  const question = inputEl.value.trim();
  if (!question) return;

  const chatBox = document.getElementById("aiChatBox");
  chatBox.innerHTML += `
    <div class="bg-blue-600 text-white p-2.5 rounded-xl rounded-tr-none ml-6 text-right">
      ${question}
    </div>
  `;
  inputEl.value = "";

  const res = await fetch("/api/ai-chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question })
  });
  const data = await res.json();

  chatBox.innerHTML += `
    <div class="bg-indigo-50 text-slate-700 p-2.5 rounded-xl rounded-tl-none mr-4">
      ${data.reply}
    </div>
  `;
  chatBox.scrollTop = chatBox.scrollHeight;
});

document.querySelectorAll("[data-nav]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-nav]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    const name = button.dataset.nav;
    if (name === "Dashboard") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    } else if (name === "Kategori & Anggaran") {
      document.querySelector("#categoryBreakdownList")?.scrollIntoView({ behavior: "smooth", block: "center" });
    } else if (name === "Laporan") {
      document.querySelector("#financeBarChart")?.scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      showToast(`${name} siap digunakan.`);
    }
  });
});

document.getElementById("notificationBtn").addEventListener("click", () => {
  showToast("Tidak ada notifikasi baru.");
});

["txModal", "goalModal"].forEach((modalId) => {
  document.getElementById(modalId).addEventListener("click", (event) => {
    if (event.target === event.currentTarget) {
      if (modalId === "txModal") closeTxModal();
      else closeGoalModal();
    }
  });
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeTxModal();
    closeGoalModal();
  }
});

loadDashboard();
