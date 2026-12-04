function initializeAccountCarousels(root = document) {
  root.querySelectorAll("[data-account-carousel]").forEach((carousel) => {
    if (carousel.dataset.carouselInitialized === "true") return;
    carousel.dataset.carouselInitialized = "true";

    const viewport = carousel.querySelector("[data-carousel-viewport]");
    const slides = [...carousel.querySelectorAll("[data-carousel-slide]")];
    const previousButton = carousel.querySelector("[data-carousel-previous]");
    const nextButton = carousel.querySelector("[data-carousel-next]");
    const status = carousel.querySelector("[data-carousel-status]");
    const controls = carousel.querySelector("[data-carousel-controls]");
    if (!viewport || !previousButton || !nextButton || !status || !controls) return;

    controls.hidden = slides.length < 2;
    if (slides.length < 2) return;

    let activeIndex = 0;
    let scrollUpdateScheduled = false;
    let pointerStart = null;
    let dragging = false;
    let suppressClick = false;
    let suppressClickTimer = null;

    const updateControls = () => {
      activeIndex = Math.max(
        0,
        Math.min(slides.length - 1, Math.round(viewport.scrollLeft / viewport.clientWidth))
      );
      previousButton.disabled = activeIndex === 0;
      nextButton.disabled = activeIndex === slides.length - 1;
      status.textContent = `${activeIndex + 1} dari ${slides.length}`;
      viewport.setAttribute(
        "aria-label",
        `Kartu saldo akun ${activeIndex + 1} dari ${slides.length}`
      );
    };

    const showSlide = (index) => {
      const boundedIndex = Math.max(0, Math.min(slides.length - 1, index));
      viewport.scrollTo({
        left: slides[boundedIndex].offsetLeft - slides[0].offsetLeft,
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "auto"
          : "smooth",
      });
    };

    previousButton.addEventListener("click", () => showSlide(activeIndex - 1));
    nextButton.addEventListener("click", () => showSlide(activeIndex + 1));
    viewport.addEventListener("pointerdown", (event) => {
      if (event.pointerType === "mouse" && event.button !== 0) return;
      if (event.target.closest("button, a, input, select, textarea, summary, form")) return;
      pointerStart = {
        x: event.clientX,
        y: event.clientY,
        scrollLeft: viewport.scrollLeft,
      };
      viewport.setPointerCapture(event.pointerId);
    });
    viewport.addEventListener("pointermove", (event) => {
      if (!pointerStart) return;
      const distanceX = event.clientX - pointerStart.x;
      const distanceY = event.clientY - pointerStart.y;
      if (!dragging) {
        if (Math.abs(distanceX) < 7 && Math.abs(distanceY) < 7) return;
        if (Math.abs(distanceY) > Math.abs(distanceX)) {
          pointerStart = null;
          if (viewport.hasPointerCapture(event.pointerId)) {
            viewport.releasePointerCapture(event.pointerId);
          }
          return;
        }
        dragging = true;
        viewport.classList.add("is-dragging");
      }
      event.preventDefault();
      viewport.scrollLeft = pointerStart.scrollLeft - distanceX;
    });
    const finishPointerDrag = () => {
      if (dragging) {
        suppressClick = true;
        window.clearTimeout(suppressClickTimer);
        suppressClickTimer = window.setTimeout(() => {
          suppressClick = false;
        }, 0);
        updateControls();
      }
      dragging = false;
      pointerStart = null;
      viewport.classList.remove("is-dragging");
    };
    viewport.addEventListener("pointerup", finishPointerDrag);
    viewport.addEventListener("pointercancel", finishPointerDrag);
    viewport.addEventListener("lostpointercapture", finishPointerDrag);
    viewport.addEventListener("click", (event) => {
      if (!suppressClick) return;
      suppressClick = false;
      window.clearTimeout(suppressClickTimer);
      event.preventDefault();
      event.stopPropagation();
    }, true);
    viewport.addEventListener("scroll", () => {
      if (scrollUpdateScheduled) return;
      scrollUpdateScheduled = true;
      requestAnimationFrame(() => {
        updateControls();
        scrollUpdateScheduled = false;
      });
    }, { passive: true });
    viewport.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" && activeIndex > 0) {
        event.preventDefault();
        showSlide(activeIndex - 1);
      } else if (event.key === "ArrowRight" && activeIndex < slides.length - 1) {
        event.preventDefault();
        showSlide(activeIndex + 1);
      }
    });

    updateControls();
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", () => initializeAccountCarousels());
} else {
  initializeAccountCarousels();
}
