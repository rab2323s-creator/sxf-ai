(() => {
  const paper = document.querySelector(".paper");
  const headings = [...paper.querySelectorAll(".paper-chapter > h2")];
  const contents = [...paper.querySelectorAll(".paper-rail a")];
  const progress = document.querySelector(".paper-progress");
  let queued = false;
  let previous = "";
  function updateReading() {
    queued = false;
    const bounds = paper.getBoundingClientRect();
    const available = Math.max(bounds.height - innerHeight, 1);
    progress.style.setProperty("--paper-progress", Math.max(0, Math.min(1, -bounds.top / available)));
    const active = headings.findLast(heading => heading.getBoundingClientRect().top <= 135)?.id || "";
    if (active === previous) return;
    previous = active;
    for (const link of contents) {
      if (link.hash === "#" + active) {
        link.setAttribute("aria-current", "location");
        if (link.offsetParent && link.closest(".paper-desktop-toc")) {
          const list = link.closest("ol");
          const bounds = list.getBoundingClientRect();
          const item = link.getBoundingClientRect();
          if (item.bottom > bounds.bottom) list.scrollTop += item.bottom - bounds.bottom;
          if (item.top < bounds.top) list.scrollTop += item.top - bounds.top;
        }
      } else {
        link.removeAttribute("aria-current");
      }
    }
  }
  function queueReading() {
    if (!queued) {
      queued = true;
      requestAnimationFrame(updateReading);
    }
  }
  addEventListener("scroll", queueReading, { passive: true });
  addEventListener("resize", queueReading);
  queueReading();

  const mobile = paper.querySelector(".paper-mobile-toc");
  mobile.addEventListener("click", event => {
    const link = event.target.closest("a");
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    mobile.open = false;
    const chapter = document.getElementById(link.hash.slice(1));
    chapter.tabIndex = -1;
    chapter.focus({ preventScroll: true });
  });

  const viewer = document.querySelector(".paper-viewer");
  if (typeof viewer.showModal === "function") {
    const image = new Image();
    viewer.querySelector("figure").prepend(image);
    const caption = viewer.querySelector("figcaption");
    let opener;
    paper.addEventListener("click", event => {
      const link = event.target.closest(".paper-figure-link");
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      opener = link;
      image.src = link.href;
      image.alt = link.querySelector("img").alt;
      caption.textContent = link.closest("figure").querySelector("figcaption")?.textContent || "";
      viewer.showModal();
      viewer.scrollTop = 0;
      image.parentElement.scrollLeft = 0;
    });
    viewer.addEventListener("close", () => opener?.focus());
  }

  if (navigator.clipboard) {
    const status = paper.querySelector(".paper-copy-status");
    for (const button of paper.querySelectorAll("[data-copy]")) {
      button.hidden = false;
      button.addEventListener("click", async () => {
        const content = document.getElementById(button.dataset.copy);
        try {
          await navigator.clipboard.writeText(content.textContent.trim());
          status.textContent = "Citation copied.";
        } catch {
          const range = document.createRange();
          range.selectNodeContents(content);
          const selection = getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          status.textContent = "Citation selected. Use your device’s copy command.";
        }
      });
    }
  }
})();
