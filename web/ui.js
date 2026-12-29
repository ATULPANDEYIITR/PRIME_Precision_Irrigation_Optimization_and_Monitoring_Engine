(() => {
  "use strict";

  const palettes = [
    { id: "emerald", label: "Emerald" },
    { id: "ocean", label: "Ocean" },
    { id: "sunset", label: "Sunset" },
    { id: "orchid", label: "Orchid" }
  ];
  const button = document.getElementById("accent-toggle");
  const paletteLabel = document.getElementById("accent-toggle-label");
  const clock = document.getElementById("local-clock");
  const navigationLinks = Array.from(document.querySelectorAll(".workspace-nav a"));
  const clockFormat = new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit"
  });

  function readSavedPalette() {
    try {
      const saved = window.localStorage.getItem("prime-accent");
      return palettes.some((palette) => palette.id === saved) ? saved : "emerald";
    } catch (_) {
      return "emerald";
    }
  }

  function applyPalette(paletteId, persist) {
    const palette = palettes.find((item) => item.id === paletteId) || palettes[0];
    document.body.dataset.accent = palette.id;
    paletteLabel.textContent = palette.label;
    button.dataset.palette = palette.id;
    button.setAttribute("aria-label", "Interface accent palette: " + palette.label + ". Activate to change.");
    if (persist) {
      try {
        window.localStorage.setItem("prime-accent", palette.id);
      } catch (_) {
        // The interface still works when browser storage is disabled.
      }
    }
  }

  function updateClock() {
    const now = new Date();
    clock.dateTime = now.toISOString();
    clock.textContent = clockFormat.format(now);
  }

  function setActiveNavigation(sectionId) {
    navigationLinks.forEach((link) => {
      const active = link.hash === "#" + sectionId;
      if (active) {
        link.setAttribute("aria-current", "location");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }

  function initializeNavigation() {
    const observedSections = navigationLinks
      .map((link) => document.querySelector(link.hash))
      .filter(Boolean);

    if (!("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver((entries) => {
      const visible = entries
        .filter((entry) => entry.isIntersecting)
        .sort((left, right) => right.intersectionRatio - left.intersectionRatio);
      if (visible.length > 0) setActiveNavigation(visible[0].target.id);
    }, {
      rootMargin: "-18% 0px -68% 0px",
      threshold: [0, 0.15, 0.35, 0.6]
    });
    observedSections.forEach((section) => observer.observe(section));
  }

  button.addEventListener("click", () => {
    const currentIndex = palettes.findIndex((palette) => palette.id === document.body.dataset.accent);
    const next = palettes[(currentIndex + 1) % palettes.length];
    applyPalette(next.id, true);
  });

  applyPalette(readSavedPalette(), false);
  updateClock();
  window.setInterval(updateClock, 1000);
  initializeNavigation();
})();
