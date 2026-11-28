/**
 * @file Citation links on magazine posts (board_detail_magazine.html).
 *
 * The server writes each citation as <a class="cite-link" href="#cite-ref-KEY">
 * and each reference as <p class="cite-item" id="cite-ref-KEY">
 * (app/services/citations.py). The viewer (board_detail_magazine.js) draws
 * every page twice, as flipping pages and as the scrolling reading mode, so a
 * reference exists twice and a plain anchor jump could land on the hidden
 * copy. A click here goes to the copy that is on screen: in page-flip mode it
 * first asks the viewer to turn to the reference's page (`magazine:goto`),
 * then scrolls the window to it and highlights it for a moment.
 */
(function initCitations() {
  const VIEWER_ID = 'magazine-viewer-root';
  /** Class the viewer root carries in scrolling reading mode. */
  const READER_CLASS = 'reader-on';
  const CITE_LINK = 'a.cite-link';
  const REFERENCE = '.cite-item';
  const REF_ID_PREFIX = 'cite-ref-';
  /** One flipping page, and the container of the scrolling reading mode. */
  const PAGE_SLIDE = '.page-slide';
  const READER = '.mag-reader-inner';
  const HIGHLIGHT_CLASS = 'is-cited';
  const HIGHLIGHT_MS = 2400;
  /** Time the viewer needs to turn a page before the reference can be measured. */
  const PAGE_TURN_MS = 450;

  const viewer = document.getElementById(VIEWER_ID);
  if (!viewer) return;

  /**
   * The copy of a reference that the current viewing mode shows.
   *
   * @param {string} id - The reference's id (cite-ref-KEY).
   * @returns {?HTMLElement} The reference in the flipping pages or in the reader.
   */
  function visibleReference(id) {
    const container = viewer.classList.contains(READER_CLASS) ? READER : PAGE_SLIDE;
    return Array.from(viewer.querySelectorAll(REFERENCE))
      .find((el) => el.id === id && el.closest(container)) || null;
  }

  /**
   * Scroll the window so a reference sits in the middle of the screen, and
   * highlight it briefly.
   *
   * @param {HTMLElement} reference - The reference entry.
   * @returns {void}
   */
  function reveal(reference) {
    const rect = reference.getBoundingClientRect();
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
    window.scrollTo({ top: Math.max(0, rect.top + window.scrollY - (window.innerHeight - rect.height) / 2), behavior });
    reference.classList.add(HIGHLIGHT_CLASS);
    setTimeout(() => reference.classList.remove(HIGHLIGHT_CLASS), HIGHLIGHT_MS);
  }

  /**
   * Go to the reference a citation link points to.
   *
   * @param {MouseEvent} event - A click inside the viewer.
   * @returns {void}
   */
  function followCitation(event) {
    const link = event.target.closest(CITE_LINK);
    if (!link || !viewer.contains(link)) return;
    let id;
    try { id = decodeURIComponent(link.hash.slice(1)); } catch (e) { return; }
    if (!id.startsWith(REF_ID_PREFIX)) return;
    const reference = visibleReference(id);
    if (!reference) return;
    event.preventDefault();

    const slide = reference.closest(PAGE_SLIDE);
    if (!slide) { reveal(reference); return; }
    const page = Array.from(viewer.querySelectorAll(PAGE_SLIDE)).indexOf(slide);
    document.dispatchEvent(new CustomEvent('magazine:goto', { detail: { page } }));
    setTimeout(() => reveal(reference), PAGE_TURN_MS);
  }

  viewer.addEventListener('click', followCitation);
})();
