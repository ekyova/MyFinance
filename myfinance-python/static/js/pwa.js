if ("serviceWorker" in navigator) {
  navigator.serviceWorker
    .register("/service-worker.js")
    .catch((error) => console.error("Service worker registration failed:", error));
}

let deferredInstallPrompt = null;
const installAppButton = document.querySelector("[data-pwa-install]");

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstallPrompt = event;
  if (installAppButton) {
    installAppButton.classList.remove("hidden");
    installAppButton.classList.add("flex");
  }
});

if (installAppButton) {
  const hideInstallButton = () => {
    installAppButton.classList.add("hidden");
    installAppButton.classList.remove("flex");
  };

  installAppButton.addEventListener("click", async () => {
    if (!deferredInstallPrompt) {
      return;
    }
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice;
    deferredInstallPrompt = null;
    hideInstallButton();
  });

  window.addEventListener("appinstalled", hideInstallButton);
}
