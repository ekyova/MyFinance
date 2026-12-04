const preferencesRoot = document.documentElement;
const savedTheme = localStorage.getItem("myfinance-theme");
const savedSidebar = localStorage.getItem("myfinance-sidebar-collapsed");
const isMobileViewport = window.matchMedia("(max-width: 767px)").matches;

if (savedTheme === "dark") preferencesRoot.classList.add("dark");
if (savedSidebar === "true" || isMobileViewport) {
  preferencesRoot.classList.add("sidebar-collapsed");
}

function updateThemeButtons() {
  const isDark = preferencesRoot.classList.contains("dark");
  document.querySelectorAll(".sidebar-theme-toggle").forEach((button) => {
    button.setAttribute("aria-label", isDark ? "Aktifkan tema terang" : "Aktifkan tema gelap");
    button.title = isDark ? "Aktifkan tema terang" : "Aktifkan tema gelap";
    button.querySelector(".theme-toggle-icon").textContent = isDark ? "☀️" : "🌙";
    button.querySelector(".sidebar-label").textContent = isDark ? "Mode terang" : "Mode gelap";
  });
}

function updateSidebarButtons() {
  const isCollapsed = preferencesRoot.classList.contains("sidebar-collapsed");
  document.querySelectorAll(".sidebar-toggle").forEach((button) => {
    button.setAttribute("aria-expanded", String(!isCollapsed));
    button.setAttribute("aria-label", isCollapsed ? "Tampilkan sidebar" : "Ciutkan sidebar");
    button.title = isCollapsed ? "Tampilkan sidebar" : "Ciutkan sidebar";
    button.textContent = isCollapsed
      ? (window.matchMedia("(max-width: 767px)").matches ? "☰" : "›")
      : "‹";
  });
}

document.querySelectorAll(".sidebar-theme-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const isDark = preferencesRoot.classList.toggle("dark");
    localStorage.setItem("myfinance-theme", isDark ? "dark" : "light");
    updateThemeButtons();
  });
});

document.querySelectorAll(".sidebar-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const isCollapsed = preferencesRoot.classList.toggle("sidebar-collapsed");
    localStorage.setItem("myfinance-sidebar-collapsed", String(isCollapsed));
    updateSidebarButtons();
  });
});

updateThemeButtons();
updateSidebarButtons();
