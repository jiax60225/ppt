(() => {
  const deck = document.querySelector(".deck");
  const slides = [...document.querySelectorAll(".slide")];
  const previous = document.getElementById("previous");
  const next = document.getElementById("next");
  const indicator = document.getElementById("page-indicator");
  if (!slides.length) {
    return;
  }
  let index = 0;
  let touchStartX = null;
  let touchStartY = null;

  function syncHash() {
    if (window.frameElement) {
      return;
    }
    try {
      history.replaceState(null, "", "#slide-" + (index + 1));
    } catch {
      // 忽略受限环境下的历史记录替换限制
    }
  }

  function showSlide(requestedIndex, updateHash = true) {
    slides[index].hidden = true;
    index = Math.min(Math.max(requestedIndex, 0), slides.length - 1);
    slides[index].hidden = false;
    previous.disabled = index === 0;
    next.disabled = index === slides.length - 1;
    indicator.textContent = (index + 1) + " / " + slides.length;
    if (updateHash) {
      syncHash();
    }
  }

  function followAnchor(href, updateHash = false) {
    if (!href || !href.startsWith("#")) {
      return false;
    }
    const slideMatch = /^#slide-(\d+)$/.exec(href);
    if (slideMatch) {
      showSlide(Number(slideMatch[1]) - 1, updateHash);
      return true;
    }
    let id = href.slice(1);
    try {
      id = decodeURIComponent(id);
    } catch {
      // 保留原始片段标识
    }
    const target = document.getElementById(id);
    const targetPage = target && slides.indexOf(target.closest(".slide"));
    if (target && targetPage >= 0) {
      showSlide(targetPage, updateHash);
      target.scrollIntoView({ block: "nearest" });
      return true;
    }
    return false;
  }

  function isInteractiveTarget(target) {
    return Boolean(
      target &&
      typeof target.closest === "function" &&
      target.closest("input, textarea, select, [contenteditable='true'], [contenteditable='']")
    );
  }

  previous.addEventListener("click", () => showSlide(index - 1));
  if (window.frameElement) {
    document.addEventListener("preview-slide", ({ detail }) => {
      if (Number.isInteger(detail)) showSlide(detail - 1, false);
    });
  }
  next.addEventListener("click", () => showSlide(index + 1));
  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) {
      return;
    }
    if (isInteractiveTarget(event.target)) {
      return;
    }

    if ((event.key === "f" || event.key === "F") && deck && document.fullscreenEnabled) {
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => {});
      } else {
        deck.requestFullscreen().catch(() => {});
      }
      event.preventDefault();
      return;
    }
    if (event.shiftKey) {
      return;
    }

    if (event.key === "ArrowRight" || event.key === "PageDown") {
      showSlide(index + 1);
    } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
      showSlide(index - 1);
    } else if (event.key === " " && !(typeof event.target?.closest === "function" && event.target.closest("button, a"))) {
      showSlide(index + 1);
    } else if (event.key === "Home") {
      showSlide(0);
    } else if (event.key === "End") {
      showSlide(slides.length - 1);
    } else {
      return;
    }
    event.preventDefault();
  });

  if (deck) {
    deck.addEventListener("touchstart", (event) => {
      if (event.touches.length !== 1) {
        touchStartX = null;
        return;
      }
      touchStartX = event.touches[0].clientX;
      touchStartY = event.touches[0].clientY;
    }, { passive: true });

    deck.addEventListener("touchend", (event) => {
      if (touchStartX === null || event.changedTouches.length !== 1) {
        touchStartX = null;
        return;
      }
      const dx = event.changedTouches[0].clientX - touchStartX;
      const dy = event.changedTouches[0].clientY - touchStartY;
      touchStartX = null;
      touchStartY = null;
      if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.5) {
        showSlide(dx < 0 ? index + 1 : index - 1);
      }
    }, { passive: true });
  }

  document.addEventListener("click", (event) => {
    const anchor = typeof event.target?.closest === "function" ? event.target.closest('a[href^="#"]') : null;
    if (anchor && followAnchor(anchor.getAttribute("href"), true)) {
      event.preventDefault();
    }
  });
  window.addEventListener("hashchange", () => followAnchor(location.hash, false));
  followAnchor(location.hash, false);
})();
