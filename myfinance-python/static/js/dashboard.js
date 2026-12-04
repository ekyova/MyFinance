const categoryColors = {
  "Makan & Minum": "#3B82F6",
  "Transportasi": "#F59E0B",
  "Belanja": "#10B981",
  "Tagihan": "#8B5CF6",
  "Tabungan": "#6366F1",
  "Lainnya": "#94A3B8"
};

const categoryIcons = {
  "Makan & Minum": "🍴",
  "Transportasi": "🚆",
  "Belanja": "🛍️",
  "Tagihan": "🧾",
  "Tabungan": "🐖",
  "Lainnya": "📦",
  "Pemasukan": "💼",
  "Transfer antar-akun": "🔁"
};

let barChartInstance = null;
let donutChartInstance = null;
let toastTimer = null;
let amountResizeObserver = null;
let recentNotifications = [];
let notificationCheckInProgress = false;
let exportCalendarMonth = null;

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

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  })[char]);
}

function csrfHeaders() {
  return {
    "Content-Type": "application/json",
    "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]').content
  };
}

function fitSummaryAmounts() {
  document.querySelectorAll(".summary-amount").forEach((element) => {
    const maxFontSize = Number(element.dataset.fitMax) || 20;
    let fontSize = maxFontSize;
    element.style.whiteSpace = "nowrap";
    element.style.fontSize = `${fontSize}px`;

    while (element.scrollWidth > element.clientWidth + 1 && fontSize > 12) {
      fontSize -= 1;
      element.style.fontSize = `${fontSize}px`;
    }

    if (element.scrollWidth > element.clientWidth + 1) {
      element.style.whiteSpace = "normal";
    }
  });
}

async function loadDashboard(keyword = "") {
  let data;
  try {
    const res = await fetch(`/api/dashboard?q=${encodeURIComponent(keyword)}`);
    if (res.status === 401) {
      window.location.assign("/login");
      return;
    }
    if (!res.ok) throw new Error("Gagal memuat data dashboard");
    data = await res.json();
  } catch (error) {
    showToast("Dashboard belum bisa dimuat. Pastikan server Flask aktif.");
    return;
  }

  const accounts = Array.isArray(data.accounts) ? data.accounts : [];
  const totalBalance = Number.isFinite(data.summary.total_balance)
    ? data.summary.total_balance
    : accounts.reduce((total, account) => total + Number(account.balance || 0), 0);
  const totalIncome = Number.isFinite(data.summary.all_time_income)
    ? data.summary.all_time_income
    : data.summary.total_income;
  document.getElementById("totalIncomeEl").textContent = formatRupiah(totalIncome);
  document.getElementById("totalExpenseEl").textContent = formatRupiah(data.summary.total_expense);
  const formattedTotalBalance = formatRupiah(totalBalance);
  document.getElementById("balanceEl").textContent = formattedTotalBalance;
  document.getElementById("dashboardTotalBalance").textContent = formattedTotalBalance;
  document.getElementById("donutTotalLabel").textContent = formatRupiah(data.summary.total_expense);
  const predictionStatus = data.summary.prediction_status;
  const hasPrediction = predictionStatus === "ready";
  document.getElementById("predictedExpenseEl").textContent = hasPrediction
    ? formatRupiah(data.summary.predicted_expense)
    : predictionStatus === "insufficient_data"
      ? "Data belum cukup"
      : "Belum ada data";
  document.getElementById("predictedExpenseHint").textContent = hasPrediction
    ? "estimasi dari rata-rata pengeluaran bulan ini"
    : predictionStatus === "insufficient_data"
      ? "prediksi tersedia setelah 14 hari bulan berjalan"
      : "menunggu data pengeluaran bulan ini";
  renderSalaryAllocation(data.summary.salary_allocation);
  requestAnimationFrame(fitSummaryAmounts);

  renderBarChart(data.monthly_history);
  renderDonutChart(data.category_totals, data.summary.total_expense);
  renderFinancialAccounts(accounts);
  renderTransactions(data.transactions, keyword);
  renderGoals(data.goals);
}

function renderFinancialAccounts(accounts) {
  const accountSelect = document.getElementById("txAccountId");
  const transferFromSelect = document.getElementById("txTransferFromId");
  const transferToSelect = document.getElementById("txTransferToId");
  const selectedAccountId = accountSelect.value;
  const transferTypeOption = document.querySelector('#txType option[value="transfer"]');
  transferTypeOption.disabled = accounts.length < 2;
  document.getElementById("quickTransferAction").disabled = accounts.length < 2;
  if (!accounts.length) {
    accountSelect.innerHTML = "";
    transferFromSelect.innerHTML = "";
    transferToSelect.innerHTML = "";
    updateTransactionFormMode();
    return;
  }

  accountSelect.innerHTML = accounts.map((account) => `
    <option value="${account.id}" ${String(account.id) === selectedAccountId || (!selectedAccountId && account.is_default) ? "selected" : ""}>
      ${escapeHtml(account.display_name)}${account.is_default ? " (Utama)" : ""}
    </option>
  `).join("");
  const transferFromId = accounts.some((account) => String(account.id) === transferFromSelect.value)
    ? transferFromSelect.value
    : String((accounts.find((account) => account.is_default) || accounts[0]).id);
  transferFromSelect.innerHTML = accounts.map((account) => `
    <option value="${account.id}" ${String(account.id) === transferFromId ? "selected" : ""}>
      ${escapeHtml(account.display_name)}
    </option>
  `).join("");
  const transferToId = accounts.some((account) => String(account.id) === transferToSelect.value && String(account.id) !== transferFromId)
    ? transferToSelect.value
    : String((accounts.find((account) => String(account.id) !== transferFromId) || accounts[0]).id);
  transferToSelect.innerHTML = accounts.map((account) => `
    <option value="${account.id}" ${String(account.id) === transferToId ? "selected" : ""}>
      ${escapeHtml(account.display_name)}
    </option>
  `).join("");
  updateTransactionFormMode();
}

function initializeDashboardTransactionSheet() {
  const sheet = document.querySelector(".dashboard-transactions-section");
  const handle = document.getElementById("dashboardTransactionSheetHandle");
  if (!sheet || !handle) return;

  const mobileViewport = window.matchMedia("(max-width: 767px)");
  let dragStartY = null;
  let suppressClickUntil = 0;

  const setExpanded = (expanded) => {
    sheet.classList.toggle("is-expanded", expanded);
    handle.setAttribute("aria-expanded", String(expanded));
    handle.setAttribute(
      "aria-label",
      expanded ? "Sembunyikan transaksi terakhir" : "Tampilkan transaksi terakhir"
    );
  };

  const syncViewport = () => {
    if (mobileViewport.matches) {
      setExpanded(sheet.classList.contains("is-expanded"));
    } else {
      sheet.classList.remove("is-expanded");
      handle.setAttribute("aria-expanded", "true");
      handle.setAttribute("aria-label", "Transaksi terakhir");
    }
  };

  handle.addEventListener("click", () => {
    if (Date.now() < suppressClickUntil) return;
    setExpanded(!sheet.classList.contains("is-expanded"));
  });

  handle.addEventListener("pointerdown", (event) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    dragStartY = event.clientY;
    handle.setPointerCapture(event.pointerId);
  });

  handle.addEventListener("pointerup", (event) => {
    if (dragStartY === null) return;
    const distance = event.clientY - dragStartY;
    dragStartY = null;
    if (Math.abs(distance) < 36) return;
    setExpanded(distance < 0);
    suppressClickUntil = Date.now() + 500;
  });

  handle.addEventListener("pointercancel", () => {
    dragStartY = null;
  });

  window.addEventListener("resize", syncViewport);
  syncViewport();
}

function updateTransactionFormMode() {
  const isTransfer = document.getElementById("txType").value === "transfer";
  const accountSelect = document.getElementById("txAccountId");
  const transferFromSelect = document.getElementById("txTransferFromId");
  const transferToSelect = document.getElementById("txTransferToId");
  const titleInput = document.getElementById("txTitle");
  const categorySelect = document.getElementById("txCategory");
  document.getElementById("txSingleAccountField").classList.toggle("hidden", isTransfer);
  document.getElementById("txTransferFields").classList.toggle("hidden", !isTransfer);
  document.getElementById("txCategoryField").classList.toggle("hidden", isTransfer);
  accountSelect.required = !isTransfer;
  transferFromSelect.required = isTransfer;
  transferToSelect.required = isTransfer;
  titleInput.required = !isTransfer;
  document.getElementById("txTitleLabel").textContent = isTransfer
    ? "Catatan (opsional)"
    : "Judul Transaksi";
  titleInput.placeholder = isTransfer
    ? "Contoh: Pindah saldo bulanan"
    : "Contoh: Gaji bulan ini, Kopi Susu";
  categorySelect.disabled = isTransfer;
  if (!isTransfer && document.getElementById("txType").value === "income") {
    categorySelect.value = "Pemasukan";
  } else if (!isTransfer && categorySelect.value === "Pemasukan") {
    categorySelect.value = "Makan & Minum";
  }
}

function renderSalaryAllocation(allocation) {
  const totalEl = document.getElementById("salaryAllocationIncome");
  const emptyEl = document.getElementById("salaryAllocationEmpty");
  const listEl = document.getElementById("salaryAllocationList");
  totalEl.textContent = allocation.income > 0
    ? formatRupiah(allocation.income)
    : "Belum ada gaji";

  if (!allocation.items.length) {
    emptyEl.classList.remove("hidden");
    listEl.classList.add("hidden");
    listEl.innerHTML = "";
    return;
  }

  emptyEl.classList.add("hidden");
  listEl.classList.remove("hidden");
  listEl.innerHTML = allocation.items.map((item) => {
    const percentage = Number(item.percentage).toLocaleString("id-ID", {
      maximumFractionDigits: 1
    });
    return `
      <article class="salary-allocation-item">
        <div class="flex items-center justify-between gap-2">
          <p class="min-w-0 text-xs font-semibold text-slate-600">${escapeHtml(item.icon)} ${escapeHtml(item.label)}</p>
          <span class="shrink-0 text-xs font-bold text-slate-500">${percentage}%</span>
        </div>
        <p class="summary-amount mt-2 text-base font-extrabold text-slate-900">${formatRupiah(item.amount)}</p>
        <div class="salary-allocation-bar">
          <span style="width: ${item.percentage}%; background-color: ${item.color}"></span>
        </div>
      </article>
    `;
  }).join("");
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
        <li class="flex items-center justify-between gap-2">
          <span class="flex min-w-0 flex-1 items-center gap-2 text-slate-600 font-medium">
            <i class="w-2.5 h-2.5 rounded-full inline-block shrink-0" style="background:${categoryColors[cat]}"></i>
            <span class="min-w-0 break-words">${cat}</span>
          </span>
          <span class="shrink-0 font-bold text-slate-800">${pct}%</span>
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
      const isTransfer = t.type === "transfer";
      const icon = categoryIcons[t.category] || "💳";
      const transactionDate = new Date(`${t.date}T00:00:00`);
      const formattedDate = Number.isNaN(transactionDate.getTime())
        ? t.date
        : new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric" }).format(transactionDate);
      const accountLabel = isTransfer
        ? `${t.from_account_label} → ${t.to_account_label}`
        : t.account_provider
        ? [t.account_provider, t.account_name !== t.account_provider ? t.account_name : ""]
          .filter(Boolean)
          .join(" · ")
        : "Belum ditautkan";
      return `
        <div class="py-3 flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="w-10 h-10 rounded-xl ${isTransfer ? "bg-blue-50" : isIncome ? "bg-emerald-50" : "bg-amber-50"} flex items-center justify-center text-base shrink-0">
              ${icon}
            </div>
            <div class="min-w-0">
              <p class="text-xs font-bold text-slate-800 truncate">${escapeHtml(t.title)}</p>
              <p class="text-[11px] text-slate-400 truncate">${escapeHtml(formattedDate)} • ${escapeHtml(t.category)} • ${escapeHtml(accountLabel)}</p>
            </div>
          </div>
          <span class="text-xs font-extrabold ${isTransfer ? "text-blue-600" : isIncome ? "text-emerald-600" : "text-rose-500"} shrink-0">
            ${isTransfer ? "↔" : isIncome ? "+" : "-"} ${formatRupiah(t.amount)}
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
      const remaining = Math.max(0, g.target_amount - g.current_amount);
      return `
        <div class="border border-slate-100 bg-slate-50/60 rounded-2xl p-3.5">
          <div class="flex items-center justify-between mb-2">
            <div class="flex items-center gap-3">
              <div class="w-11 h-11 rounded-xl bg-white border border-slate-200/70 flex items-center justify-center text-xl">
                ${g.icon || "🎯"}
              </div>
              <div>
                <p class="text-xs font-bold text-slate-800">${escapeHtml(g.name)}</p>
                <p class="text-[11px] text-slate-500 mt-0.5">
                  <strong class="text-slate-700">${formatRupiah(g.current_amount)}</strong> / ${formatRupiah(g.target_amount)}
                </p>
              </div>
            </div>
            <div class="text-right">
              <span class="text-xs font-extrabold text-blue-600">${pct}%</span>
              <button type="button" data-open-goal-deposit data-goal-id="${g.id}" data-goal-name="${escapeHtml(g.name)}" data-remaining="${remaining}" data-monthly-contribution="${g.monthly_contribution || ""}" data-deposit-day="${g.deposit_day || ""}" class="block text-[10px] ${remaining > 0 ? "text-emerald-600" : "text-blue-600"} font-semibold hover:underline mt-0.5">${remaining > 0 ? "+ Setor" : "Atur pengingat"}</button>
            </div>
          </div>
          <div class="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
            <div class="h-full bg-blue-600 rounded-full transition-all duration-300" style="width: ${pct}%"></div>
          </div>
          <p class="mt-3 border-t border-slate-200 pt-3 text-[10px] text-slate-500">
            ${g.deposit_day
              ? `Pengingat ${formatRupiah(g.monthly_contribution)} setiap tanggal ${g.deposit_day}.`
              : "Atur nominal dan tanggal pengingat melalui tombol Setor."}
          </p>
        </div>
      `;
    })
    .join("");
}

function openTxModal(transactionType) {
  const typeSelect = document.getElementById("txType");
  if (transactionType === "transfer" && typeSelect.querySelector('option[value="transfer"]').disabled) {
    showToast("Tambahkan akun lain sebelum mencatat transfer.");
    return;
  }
  if (transactionType) {
    typeSelect.value = transactionType;
    updateTransactionFormMode();
  }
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
function openGoalDepositModal(
  goalId,
  goalName,
  remaining,
  monthlyContribution,
  depositDay
) {
  const modal = document.getElementById("goalDepositModal");
  document.getElementById("goalDepositForm").reset();
  document.getElementById("goalReminderForm").reset();
  const canDeposit = remaining > 0;
  document.getElementById("goalDepositGoalId").value = goalId;
  document.getElementById("goalDepositTitle").textContent = canDeposit
    ? `Setor ke ${goalName}`
    : `Pengaturan ${goalName}`;
  document.getElementById("goalDepositRemaining").textContent = canDeposit
    ? `Sisa target: ${formatRupiah(remaining)}`
    : "";
  document.getElementById("goalDepositForm").classList.toggle("hidden", !canDeposit);
  document.getElementById("goalDepositCompleteNotice").classList.toggle(
    "hidden",
    canDeposit
  );
  document.getElementById("goalDepositAmount").max = remaining;
  document.getElementById("goalDepositDate").value =
    document.getElementById("goalDepositDate").max;
  document.getElementById("goalReminderGoalId").value = goalId;
  document.getElementById("goalReminderAmount").value = monthlyContribution || "";
  document.getElementById("goalReminderDay").value = depositDay || "";
  document.getElementById("clearGoalReminderButton").classList.toggle(
    "hidden",
    !monthlyContribution || !depositDay
  );
  modal.classList.remove("hidden");
  modal.classList.add("flex");
}
function closeGoalDepositModal() {
  const modal = document.getElementById("goalDepositModal");
  modal.classList.remove("flex");
  modal.classList.add("hidden");
}
function openExportModal() {
  const form = document.getElementById("exportForm");
  form.reset();
  const endDate = document.getElementById("exportEndDate").value;
  exportCalendarMonth = new Date(`${endDate}T00:00:00`);
  updateExportRangeDisplay();
  renderExportCalendar();
  const modal = document.getElementById("exportModal");
  modal.classList.remove("hidden");
  modal.classList.add("flex");
}
function closeExportModal() {
  document.getElementById("exportCalendar").classList.add("hidden");
  document.getElementById("exportRangeButton").setAttribute("aria-expanded", "false");
  const modal = document.getElementById("exportModal");
  modal.classList.remove("flex");
  modal.classList.add("hidden");
}
function formatExportDate(dateString, options = { day: "numeric", month: "short", year: "numeric" }) {
  return new Intl.DateTimeFormat("id-ID", options)
    .format(new Date(`${dateString}T00:00:00`));
}
function updateExportRangeDisplay() {
  const startDate = document.getElementById("exportStartDate").value;
  const endDate = document.getElementById("exportEndDate").value;
  const rangeButton = document.getElementById("exportRangeButton");
  const hint = document.getElementById("exportRangeHint");
  if (!startDate) {
    rangeButton.textContent = "Pilih rentang tanggal";
    hint.textContent = "Pilih tanggal awal, lalu tanggal akhir.";
  } else if (!endDate) {
    rangeButton.textContent = `Pilih tanggal akhir setelah ${formatExportDate(startDate)}`;
    hint.textContent = `Tanggal awal: ${formatExportDate(startDate)}. Pilih tanggal akhir.`;
  } else {
    rangeButton.textContent =
      `${formatExportDate(startDate)} – ${formatExportDate(endDate)}`;
    hint.textContent =
      `Rentang terpilih: ${formatExportDate(startDate)} sampai ${formatExportDate(endDate)}.`;
  }
}
function renderExportCalendar() {
  const startInput = document.getElementById("exportStartDate");
  const endInput = document.getElementById("exportEndDate");
  const minDate = startInput.min;
  const maxDate = endInput.max;
  const monthDate = exportCalendarMonth || new Date(`${maxDate}T00:00:00`);
  const year = monthDate.getFullYear();
  const month = monthDate.getMonth();
  const monthStart = new Date(year, month, 1);
  const dayCount = new Date(year, month + 1, 0).getDate();
  const previousMonthEnd = new Date(year, month, 0);
  const nextMonthStart = new Date(year, month + 1, 1);
  const previousButton = document.getElementById("exportCalendarPrev");
  const nextButton = document.getElementById("exportCalendarNext");
  previousButton.disabled = previousMonthEnd < new Date(`${minDate}T00:00:00`);
  nextButton.disabled = nextMonthStart > new Date(`${maxDate}T00:00:00`);
  previousButton.classList.toggle("opacity-40", previousButton.disabled);
  nextButton.classList.toggle("opacity-40", nextButton.disabled);
  document.getElementById("exportCalendarMonth").textContent =
    new Intl.DateTimeFormat("id-ID", { month: "long", year: "numeric" }).format(monthDate);

  const days = document.getElementById("exportCalendarDays");
  const cells = Array.from({ length: monthStart.getDay() }, () =>
    '<span aria-hidden="true"></span>'
  );
  const startDate = startInput.value;
  const endDate = endInput.value;
  for (let day = 1; day <= dayCount; day += 1) {
    const dateString = [
      year,
      String(month + 1).padStart(2, "0"),
      String(day).padStart(2, "0")
    ].join("-");
    const disabled = dateString < minDate || dateString > maxDate;
    const isEndpoint = dateString === startDate || dateString === endDate;
    const isInRange = Boolean(startDate && endDate)
      && dateString >= startDate
      && dateString <= endDate;
    const colorClass = isEndpoint
      ? "bg-blue-600 text-white font-bold"
      : isInRange
        ? "bg-blue-100 text-blue-700"
        : "text-slate-700 hover:bg-slate-100";
    cells.push(`
      <button
        type="button"
        data-export-date="${dateString}"
        aria-label="${formatExportDate(dateString, { day: "numeric", month: "long", year: "numeric" })}"
        aria-pressed="${isEndpoint}"
        ${disabled ? "disabled" : ""}
        class="mx-auto h-8 w-8 rounded-full ${colorClass} ${disabled ? "cursor-not-allowed opacity-30" : ""}"
      >${day}</button>
    `);
  }
  days.innerHTML = cells.join("");
}
function selectExportDate(selectedDate) {
  const startInput = document.getElementById("exportStartDate");
  const endInput = document.getElementById("exportEndDate");
  if (!startInput.value || endInput.value) {
    startInput.value = selectedDate;
    endInput.value = "";
  } else if (selectedDate < startInput.value) {
    startInput.value = selectedDate;
    endInput.value = "";
  } else {
    endInput.value = selectedDate;
  }
  exportCalendarMonth = new Date(`${selectedDate}T00:00:00`);
  updateExportRangeDisplay();
  renderExportCalendar();
}

document.getElementById("txForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const isTransfer = document.getElementById("txType").value === "transfer";
  const payload = isTransfer
    ? {
        from_account_id: document.getElementById("txTransferFromId").value,
        to_account_id: document.getElementById("txTransferToId").value,
        amount: document.getElementById("txAmount").value,
        transfer_date: document.getElementById("txDate").value,
        note: document.getElementById("txTitle").value
      }
    : {
        title: document.getElementById("txTitle").value,
        type: document.getElementById("txType").value,
        category: document.getElementById("txCategory").value,
        amount: Number(document.getElementById("txAmount").value),
        date: document.getElementById("txDate").value,
        account_id: Number(document.getElementById("txAccountId").value)
      };
  try {
    const res = await fetch(isTransfer ? "/accounts/transfers" : "/api/transactions", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Gagal menyimpan transaksi.");
    e.target.reset();
    updateTransactionFormMode();
    closeTxModal();
    showToast(data.warning || data.message || "Transaksi berhasil disimpan.");
    await loadDashboard();
  } catch (error) {
    showToast(error.message || "Transaksi gagal disimpan.");
  }
});

document.getElementById("txType").addEventListener("change", updateTransactionFormMode);

document.getElementById("goalForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const currentAmount = Number(document.getElementById("goalCurrent").value);
  const currentAmountDate = document.getElementById("goalCurrentDate").value;
  if (currentAmount > 0 && !currentAmountDate) {
    showToast("Pilih tanggal saldo awal disetor.");
    return;
  }
  try {
    const res = await fetch("/api/goals", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({
        name: document.getElementById("goalName").value,
        current_amount: currentAmount,
        current_amount_date: currentAmount > 0 ? currentAmountDate : null,
        target_amount: Number(document.getElementById("goalTarget").value)
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Gagal menyimpan tujuan.");
  } catch (error) {
    showToast(error.message || "Tujuan finansial gagal disimpan.");
    return;
  }
  e.target.reset();
  closeGoalModal();
  const initialDepositMessage = currentAmount > 0
    ? " Saldo awal juga masuk ke riwayat Tabungan."
    : "";
  showToast(`Tujuan finansial berhasil dibuat.${initialDepositMessage}`);
  await loadDashboard();
});

document.getElementById("goalsContainer").addEventListener("click", (event) => {
  const button = event.target.closest("[data-open-goal-deposit]");
  if (!button) return;
  openGoalDepositModal(
    button.dataset.goalId,
    button.dataset.goalName,
    Number(button.dataset.remaining),
    Number(button.dataset.monthlyContribution),
    Number(button.dataset.depositDay)
  );
});

document.getElementById("goalDepositForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const goalId = document.getElementById("goalDepositGoalId").value;
  try {
    const response = await fetch(`/api/goals/${goalId}/save`, {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({
        amount: Number(document.getElementById("goalDepositAmount").value),
        date: document.getElementById("goalDepositDate").value
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Setoran gagal dicatat.");
    event.target.reset();
    closeGoalDepositModal();
    showToast(data.message);
    await loadDashboard();
  } catch (error) {
    showToast(error.message);
  }
});

document.getElementById("goalReminderForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  await saveGoalSchedule(
    document.getElementById("goalReminderGoalId").value,
    Number(document.getElementById("goalReminderAmount").value),
    Number(document.getElementById("goalReminderDay").value)
  );
});

document.getElementById("clearGoalReminderButton").addEventListener("click", async () => {
  await clearGoalSchedule(document.getElementById("goalReminderGoalId").value);
});

document.getElementById("exportRangeButton").addEventListener("click", () => {
  const calendar = document.getElementById("exportCalendar");
  const opening = calendar.classList.contains("hidden");
  calendar.classList.toggle("hidden", !opening);
  document.getElementById("exportRangeButton").setAttribute(
    "aria-expanded",
    String(opening)
  );
});

document.getElementById("exportCalendarPrev").addEventListener("click", () => {
  if (document.getElementById("exportCalendarPrev").disabled) return;
  exportCalendarMonth = new Date(
    exportCalendarMonth.getFullYear(),
    exportCalendarMonth.getMonth() - 1,
    1
  );
  renderExportCalendar();
});

document.getElementById("exportCalendarNext").addEventListener("click", () => {
  if (document.getElementById("exportCalendarNext").disabled) return;
  exportCalendarMonth = new Date(
    exportCalendarMonth.getFullYear(),
    exportCalendarMonth.getMonth() + 1,
    1
  );
  renderExportCalendar();
});

document.getElementById("exportCalendarDays").addEventListener("click", (event) => {
  const dayButton = event.target.closest("[data-export-date]");
  if (!dayButton || dayButton.disabled) return;
  selectExportDate(dayButton.dataset.exportDate);
});

document.getElementById("exportForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const startDate = document.getElementById("exportStartDate").value;
  const endDate = document.getElementById("exportEndDate").value;
  if (!startDate || !endDate) {
    showToast("Pilih tanggal awal dan tanggal akhir terlebih dahulu.");
    return;
  }
  if (startDate > endDate) {
    showToast("Tanggal awal tidak boleh melewati tanggal akhir.");
    return;
  }
  const query = new URLSearchParams({
    format: document.getElementById("exportFormat").value,
    start_date: startDate,
    end_date: endDate
  });
  closeExportModal();
  window.location.href = `/api/transactions/export?${query.toString()}`;
});

async function requestBrowserNotificationPermission() {
  if (!("Notification" in window)) return false;
  if (Notification.permission === "default") {
    await Notification.requestPermission();
  }
  return Notification.permission === "granted";
}

async function saveGoalSchedule(goalId, amount, day) {
  let browserNotificationsAllowed = false;
  let permissionRequestFailed = false;
  try {
    browserNotificationsAllowed = await requestBrowserNotificationPermission();
  } catch (error) {
    permissionRequestFailed = true;
  }
  try {
    const data = await postSettings(`/api/goals/${goalId}/schedule`, {
      monthly_contribution: amount,
      deposit_day: day
    });
    const permissionMessage = permissionRequestFailed
      ? " Izin notifikasi browser gagal diminta."
      : browserNotificationsAllowed
        ? ""
        : " Notifikasi dalam aplikasi tetap aktif; izin browser belum diberikan.";
    document.getElementById("clearGoalReminderButton").classList.remove("hidden");
    showToast(`${data.message}${permissionMessage}`);
    await loadDashboard();
  } catch (error) {
    showToast(error.message);
  }
}

async function clearGoalSchedule(goalId) {
  try {
    const data = await postSettings(`/api/goals/${goalId}/schedule`, {
      monthly_contribution: 0,
      deposit_day: null
    });
    document.getElementById("goalReminderAmount").value = "";
    document.getElementById("goalReminderDay").value = "";
    document.getElementById("clearGoalReminderButton").classList.add("hidden");
    showToast(data.message);
    await loadDashboard();
  } catch (error) {
    showToast(error.message);
  }
}

document.getElementById("searchInput").addEventListener("input", (e) => {
  loadDashboard(e.target.value);
});

document.querySelectorAll("[data-nav]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-nav]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});

document.getElementById("notificationBtn").addEventListener("click", () => {
  showToast(recentNotifications.length
    ? recentNotifications.join(" ")
    : "Tidak ada pengingat tabungan baru.");
  recentNotifications = [];
});

async function checkDueNotifications(showError = true) {
  if (notificationCheckInProgress) return;
  notificationCheckInProgress = true;
  try {
    const response = await fetch("/api/notifications");
    if (response.status === 401) {
      window.location.assign("/login");
      return;
    }
    if (!response.ok) throw new Error("Gagal memeriksa pengingat tabungan.");
    const data = await response.json();
    data.notifications.forEach((reminder) => {
      const message = `Waktunya menabung ${formatRupiah(reminder.amount)} untuk ${reminder.goal_name}.`;
      recentNotifications.push(message);
      showToast(message);
      if ("Notification" in window && Notification.permission === "granted") {
        try {
          new Notification("Jadwal menabung", {
            body: message,
            tag: `goal-${reminder.goal_id}-${reminder.reminder_month}`
          });
        } catch (error) {
          showToast("Notifikasi desktop tidak bisa ditampilkan oleh browser.");
        }
      }
    });
  } catch (error) {
    if (showError) showToast(error.message);
  } finally {
    notificationCheckInProgress = false;
  }
}

if ("ResizeObserver" in window) {
  amountResizeObserver = new ResizeObserver(fitSummaryAmounts);
  document.querySelectorAll(".summary-amount").forEach((element) => {
    amountResizeObserver.observe(element.parentElement);
  });
} else {
  window.addEventListener("resize", fitSummaryAmounts);
}

["txModal", "goalModal", "goalDepositModal", "exportModal"].forEach((modalId) => {
  document.getElementById(modalId).addEventListener("click", (event) => {
    if (event.target === event.currentTarget) {
      if (modalId === "txModal") closeTxModal();
      else if (modalId === "goalModal") closeGoalModal();
      else if (modalId === "goalDepositModal") closeGoalDepositModal();
      else closeExportModal();
    }
  });
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeTxModal();
    closeGoalModal();
    closeGoalDepositModal();
    closeExportModal();
  }
});

initializeDashboardTransactionSheet();
loadDashboard();
checkDueNotifications();
window.setInterval(() => checkDueNotifications(false), 60 * 1000);
