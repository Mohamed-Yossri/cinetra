(() => {
  const panel = document.querySelector("[data-watch-notes]");
  const video = document.querySelector(".video-panel video");
  if (!panel || !video) return;
  const chapters = JSON.parse(document.querySelector("#watch-chapters").textContent);
  const search = panel.querySelector("[data-transcript-search]");
  const status = panel.querySelector("[data-transcript-status]");
  const follow = panel.querySelector("[data-transcript-follow]");
  const list = panel.querySelector(".transcript-list");
  let current = null;
  const rows = chapters.map(chapter => ({...chapter,
    element: panel.querySelector(`[data-transcript-scene="${chapter.number}"]`),
    link: panel.querySelector(`[data-chapter="${chapter.number}"]`),
  }));
  panel.addEventListener("click", event => {
    const button = event.target.closest("[data-seek]");
    if (!button) return;
    const start = Number(button.dataset.seek);
    if (!Number.isFinite(start) || start < 0) return;
    video.currentTime = start;
    video.play().catch(() => {});
    update();
    video.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "center"});
  });
  function reveal(row) {
    if (!row || row.element.hidden) return;
    list.scrollTo({top: list.scrollTop + row.element.getBoundingClientRect().top - list.getBoundingClientRect().top - 8, behavior: "instant"});
  }
  function update() {
    const row = rows.find(row => row.start !== null && video.currentTime >= row.start && video.currentTime < row.end);
    const number = row?.number ?? null;
    if (number === current) return;
    current = number;
    for (const item of rows) {
      const active = item.number === current;
      item.element.classList.toggle("is-current", active);
      item.link?.classList.toggle("is-current", active);
      if (active) item.link?.setAttribute("aria-current", "true");
      else item.link?.removeAttribute("aria-current");
    }
    if (follow.checked) reveal(row);
  }
  function highlight(element, text, term) {
    element.replaceChildren();
    let cursor = 0, position;
    const lower = text.toLocaleLowerCase();
    while (term && (position = lower.indexOf(term, cursor)) !== -1) {
      element.append(document.createTextNode(text.slice(cursor, position)));
      const mark = document.createElement("mark");
      mark.textContent = text.slice(position, position + term.length);
      element.append(mark);
      cursor = position + term.length;
    }
    element.append(document.createTextNode(text.slice(cursor)));
  }
  search.addEventListener("input", () => {
    const term = search.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const row of rows) {
      const match = `${row.title} ${row.text}`.toLocaleLowerCase().includes(term);
      row.element.hidden = !match;
      if (row.link) row.link.hidden = !match;
      if (match) count++;
      highlight(row.element.querySelector("[data-transcript-text]"), row.text, term);
    }
    status.textContent = `${count} ${term ? "matching " : ""}scene${count === 1 ? "" : "s"}`;
    panel.querySelector("[data-transcript-empty]").hidden = count !== 0;
  });
  follow.addEventListener("change", () => { if (follow.checked) reveal(rows.find(row => row.number === current)); });
  for (const type of ["wheel", "touchstart"]) list.addEventListener(type, () => { follow.checked = false; }, {passive: true});
  video.addEventListener("timeupdate", update);
  video.addEventListener("seeked", update);
  update();
})();
