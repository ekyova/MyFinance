function showAccountSettingsNotice(message, isError = false) {
  const notice = document.getElementById("accountSettingsNotice");
  notice.textContent = message;
  notice.className = isError
    ? "rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 mb-5"
    : "rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 mb-5";
}

async function postAccountSettings(url, payload) {
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrfToken
    },
    body: JSON.stringify(payload)
  });
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error("Respons server tidak valid. Coba lagi.");
  }
  if (!response.ok) {
    throw new Error(data.error || "Pengaturan gagal disimpan.");
  }
  return data;
}

const salaryAllocationForm = document.getElementById("salaryAllocationForm");
const salaryAllocationRows = document.getElementById("salaryAllocationRows");
const salaryAllocationRowTemplate = document.getElementById("salaryAllocationRowTemplate");
const salaryAllocationInitial = JSON.parse(
  salaryAllocationRows.dataset.initialAllocations
);

function updateSalaryAllocationTotal() {
  const percentages = [...salaryAllocationRows.querySelectorAll("[data-salary-percentage]")]
    .map((input) => Number(input.value) || 0);
  const total = percentages.reduce((sum, percentage) => sum + percentage, 0);
  const totalElement = document.getElementById("salaryAllocationTotal");
  totalElement.textContent =
    `Total: ${Number(total.toFixed(1)).toLocaleString("id-ID")}%`;
  totalElement.classList.toggle("text-emerald-600", Math.abs(total - 100) < 0.000001);
  totalElement.classList.toggle("text-rose-600", Math.abs(total - 100) >= 0.000001);
}

function addSalaryAllocationRow(allocation = {}) {
  const row = salaryAllocationRowTemplate.content.firstElementChild.cloneNode(true);
  row.querySelector("[data-salary-label]").value = allocation.label || "";
  row.querySelector("[data-salary-percentage]").value =
    allocation.percentage === undefined ? "" : allocation.percentage;
  const iconSelect = row.querySelector("[data-salary-icon]");
  if (allocation.icon) iconSelect.value = allocation.icon;
  row.querySelector("[data-remove-salary-allocation]").addEventListener("click", () => {
    if (salaryAllocationRows.children.length === 1) {
      showAccountSettingsNotice("Minimal harus ada satu kategori pembagian gaji.", true);
      return;
    }
    row.remove();
    updateSalaryAllocationTotal();
  });
  salaryAllocationRows.append(row);
  updateSalaryAllocationTotal();
}

salaryAllocationInitial.forEach(addSalaryAllocationRow);
if (!salaryAllocationInitial.length) addSalaryAllocationRow();

document.getElementById("addSalaryAllocation").addEventListener("click", () => {
  addSalaryAllocationRow();
});

salaryAllocationForm.addEventListener("input", updateSalaryAllocationTotal);

salaryAllocationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const allocations = [...salaryAllocationRows.querySelectorAll("[data-salary-allocation-row]")]
    .map((row) => ({
      label: row.querySelector("[data-salary-label]").value.trim(),
      icon: row.querySelector("[data-salary-icon]").value,
      percentage: Number(row.querySelector("[data-salary-percentage]").value)
    }));
  const total = allocations.reduce((sum, allocation) => sum + allocation.percentage, 0);
  if (Math.abs(total - 100) >= 0.000001) {
    showAccountSettingsNotice("Jumlah seluruh persentase harus tepat 100%.", true);
    return;
  }
  try {
    const data = await postAccountSettings(
      "/api/settings/salary-allocation",
      { allocations }
    );
    showAccountSettingsNotice(data.message);
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

document.getElementById("accountNameForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await postAccountSettings("/api/settings/name", {
      name: document.getElementById("accountName").value
    });
    document.getElementById("sidebarAccountName").textContent = data.name;
    showAccountSettingsNotice(data.message);
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

const animalAvatarForm = document.getElementById("animalAvatarForm");
const selectedAnimalAvatar = document.getElementById("selectedAnimalAvatar");
const animalAvatarOptionsContainer = document.getElementById("animalAvatarOptions");
const toggleAnimalAvatarOptions = document.getElementById("toggleAnimalAvatarOptions");
const currentAnimalAvatarPreview = document.getElementById("currentAnimalAvatarPreview");
const currentAnimalAvatarName = document.getElementById("currentAnimalAvatarName");
const animalAvatarOptions = [...document.querySelectorAll("[data-animal-avatar]")];

toggleAnimalAvatarOptions.addEventListener("click", () => {
  animalAvatarOptionsContainer.hidden = !animalAvatarOptionsContainer.hidden;
  toggleAnimalAvatarOptions.setAttribute(
    "aria-expanded",
    String(!animalAvatarOptionsContainer.hidden)
  );
});

animalAvatarOptions.forEach((button) => {
  button.addEventListener("click", () => {
    selectedAnimalAvatar.value = button.dataset.animalAvatar;
    animalAvatarOptions.forEach((option) => {
      option.setAttribute(
        "aria-pressed",
        String(option === button)
      );
    });
  });
});

animalAvatarForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const selectedOption = animalAvatarOptions.find(
    (option) => option.dataset.animalAvatar === selectedAnimalAvatar.value
  );
  if (!selectedOption) {
    showAccountSettingsNotice("Avatar yang dipilih tidak valid.", true);
    return;
  }

  try {
    const data = await postAccountSettings("/api/settings/avatar", {
      avatar: selectedAnimalAvatar.value
    });
    const selectedImage = selectedOption.querySelector(".animal-avatar-option-image");
    currentAnimalAvatarPreview.textContent = selectedImage.textContent;
    currentAnimalAvatarPreview.style.setProperty(
      "--animal-avatar-background",
      selectedImage.style.getPropertyValue("--animal-avatar-background")
    );
    currentAnimalAvatarName.textContent = selectedOption.querySelector(
      ".animal-avatar-option-name"
    ).textContent;
    animalAvatarOptionsContainer.hidden = true;
    toggleAnimalAvatarOptions.setAttribute("aria-expanded", "false");
    showAccountSettingsNotice(data.message);
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

document.getElementById("accountPasswordForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await postAccountSettings("/api/settings/password", {
      current_password: document.getElementById("currentPassword").value,
      new_password: document.getElementById("newPassword").value,
      password_confirmation: document.getElementById("confirmNewPassword").value
    });
    event.target.reset();
    showAccountSettingsNotice(data.message);
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

document.getElementById("deleteAccountDataForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!window.confirm("Semua transaksi, tujuan, transfer, dan rekening bank/dompet digital akan dihapus permanen. Akun login tetap bisa digunakan. Lanjutkan?")) return;
  try {
    const data = await postAccountSettings("/api/settings/data", {
      current_password: document.getElementById("deleteCurrentPassword").value,
      confirmation: document.getElementById("deleteConfirmation").value
    });
    event.target.reset();
    showAccountSettingsNotice(data.message);
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

document.getElementById("deleteAccountForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!window.confirm("Akun dan semua datanya akan dihapus permanen. Tindakan ini tidak bisa dibatalkan. Lanjutkan?")) return;
  try {
    await postAccountSettings("/api/settings/account", {
      current_password: document.getElementById("deleteAccountPassword").value,
      confirmation: document.getElementById("deleteAccountConfirmation").value
    });
    window.location.assign("/login?account_deleted=1");
  } catch (error) {
    showAccountSettingsNotice(error.message, true);
  }
});

updateSalaryAllocationTotal();
