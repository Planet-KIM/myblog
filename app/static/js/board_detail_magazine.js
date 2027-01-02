/**
 * @file Magazine post page (board_detail_magazine.html): the page-flip viewer
 * built from the post's content blocks (with a linear reading mode for small
 * screens and print, and view options for two-page spreads and full width that
 * are remembered in this browser; showing bilingual text in both languages
 * switches to the reading mode; photos keep their overlay text and the text
 * blocks laid on them, also in the reading mode; its images get the width and height
 * the server sends as imageSizes in #board-detail-data, so they hold their space
 * before they load, and the smaller copies the server lists as imageSources
 * become their srcset, with sizes set from the width each is drawn at), the name prompt of the "save as layout
 * template" form, and hiding a duplicated title in HTML-bodied posts. The
 * viewer lists its pages by their headings ("목차"), announces its page (`magazine:page`) and turns to one on request
 * (`magazine:goto`) so reading_position.js can remember where a reader was. The
 * action bar, scroll progress and recent-posts history are shared with the
 * Markdown page in board_detail.js.
 *
 * Load it WITHOUT defer right after board_detail.js: the viewer is built while
 * the page is parsed, before _reading_enhancements.html adds code-block
 * headers to it. Block geometry and borders go to board_detail_magazine.css as
 * --mag-* custom properties; only measured values (scale, offset, height) are
 * written as inline styles.
 */
(function initBoardDetailMagazine() {
  /**
   * Build the page-flip viewer (slides, nav bar, dots, reading-mode toggle and
   * reader) into #magazine-viewer-root from the #content-blocks-data JSON.
   * Draws v3 pages, a v2 page or a v1 block array; the server shows the HTML
   * body instead for anything else (app/services/content_blocks.has_layout
   * mirrors this check). Does nothing when the root, the data or any page is
   * missing.
   *
   * @returns {void}
   */
  function initPageViewer() {
    const root = document.getElementById('magazine-viewer-root');
    if (!root) return;
    const raw = document.getElementById('content-blocks-data');
    if (!raw) return;

    let data;
    try { data = JSON.parse(raw.textContent); } catch { return; }

    // 올린 이미지의 크기 {src: [너비, 높이]} — 서버가 #board-detail-data 에 넣어 준다.
    // 읽기 모드의 <img> 에 적어 두면 이미지를 받기 전에도 칸이 잡혀 아래 글이 밀리지 않는다
    // 작은 판 목록 {src: srcset} 도 같이 온다 (services/image_variants.py): 그려지는 폭은
    // 여기서만 알 수 있으므로 sizes 는 배치가 끝난 뒤 setPhotoSizes / setReaderImageSizes 가 적는다
    let imageSizes = {}, imageSources = {};
    try {
      const detail = JSON.parse(document.getElementById('board-detail-data').textContent);
      imageSizes = detail.imageSizes || {};
      imageSources = detail.imageSources || {};
    } catch { /* 크기 정보가 없으면 전처럼 그린다 */ }

    /**
     * The width and height attributes for a reader image, when its size is known.
     *
     * @param {string} src - The image block's address.
     * @returns {string} ` width="…" height="…"`, or an empty string.
     */
    function sizeAttrs(src) {
      const size = imageSizes[src];
      if (!Array.isArray(size) || !(size[0] > 0) || !(size[1] > 0)) return '';
      return ` width="${Math.round(size[0])}" height="${Math.round(size[1])}"`;
    }

    /**
     * The srcset attribute of an image, when the server offers smaller copies of it.
     *
     * @param {string} src - The image block's address.
     * @returns {string} ` srcset="…"`, or an empty string.
     */
    function sourceAttrs(src) {
      const set = imageSources[src];
      return typeof set === 'string' && set ? ` srcset="${escapeAttr(set)}"` : '';
    }

    /**
     * How wide a photo is drawn in its block, in canvas px. The block is filled
     * by cropping (object-fit: cover), so a photo wider in shape than its block
     * is drawn wider than the block.
     *
     * @param {Object} b - Image block (w and h in canvas px).
     * @returns {number} The drawn width; the block's width when the photo's size is unknown.
     */
    function coverWidth(b) {
      const w = num(b.w, 0), h = num(b.h, 0), size = imageSizes[b.src];
      if (!Array.isArray(size) || !(size[0] > 0) || !(size[1] > 0)) return w;
      return Math.max(w, h * size[0] / size[1]);
    }

    /**
     * Tell the browser how wide the photos of a scaled canvas are drawn, so it
     * takes the matching copy from their srcset.
     *
     * @param {Element} scope - A slide or a reader figure.
     * @param {number} scale - The scale its canvas is drawn at.
     * @returns {void}
     */
    function setPhotoSizes(scope, scale) {
      scope.querySelectorAll('img.mag-block-img[data-cover-w]').forEach(img => {
        const px = Math.ceil((+img.dataset.coverW || 0) * scale);
        if (px > 0) img.sizes = px + 'px';
      });
    }

    /**
     * Markup of one block, positioned in percent of its parent canvas.
     * A photo starts as loading="lazy" so nothing is fetched before its drawn
     * width is known; scaleSlides() switches the pages' photos to eager.
     *
     * @param {Object} b - Block from content_blocks.
     * @param {number} x - Left edge, % of the canvas width.
     * @param {number} y - Top edge, % of the canvas height.
     * @param {number} w - Width, % of the canvas width.
     * @param {number} h - Height, % of the canvas height.
     * @returns {string} A .mag-block element (photos carry their overlay text).
     */
    function blockHTML(b, x, y, w, h) {
      const radius = num(b.borderRadius, 0);
      const br = b.showBorder ? (radius >= 9999 ? '9999px' : `${radius}px`) : '';
      const border = b.showBorder ? `--mag-bw:${num(b.borderWidth, 1)}px;--mag-bc:${borderColor(b.borderColor)};--mag-br:${br};` : '';
      const cls = 'mag-block' + (b.showBorder ? ' mag-block-bordered' : '');
      const s = `--mag-x:${x.toFixed(3)}%;--mag-y:${y.toFixed(3)}%;--mag-w:${w.toFixed(3)}%;--mag-h:${h.toFixed(3)}%;${border}`;
      if (b.type === 'image' && b.src) {
        const ox = num(b.imgOffsetX, 50).toFixed(1), oy = num(b.imgOffsetY, 50).toFixed(1);
        return `<div class="${cls}" style="${s}"><img class="mag-block-img${filterClass(b.imgFilter)}" src="${escapeAttr(b.src)}"${sourceAttrs(b.src)} data-cover-w="${coverWidth(b).toFixed(1)}" loading="lazy" style="--mag-ox:${ox}%;--mag-oy:${oy}%;">${overlayHTML(b)}</div>`;
      }
      if (b.type === 'spacer') return `<div class="${cls}" style="${s}"></div>`;
      return `<div class="${cls}${b.dropCap ? ' mag-dropcap' : ''}" style="${s}">${htmlField(b.content)}</div>`;
    }

    /**
     * Overlay text of a photo block (see static/css/mag-overlay.css).
     * Position and tone are limited to the known values.
     *
     * @param {Object} b - Image block.
     * @returns {string} The .mag-overlay element, or '' when the photo has none.
     */
    function overlayHTML(b) {
      if (!b.overlay) return '';
      const pos = OVERLAY_POSITIONS.includes(b.overlayPos) ? b.overlayPos : 'bottom';
      const tone = OVERLAY_TONES.includes(b.overlayTone) ? b.overlayTone : 'band-dark';
      return `<div class="mag-overlay mag-overlay--${pos} mag-overlay--${tone}">${htmlField(b.overlay)}</div>`;
    }

    /**
     * Find the text blocks laid on top of a photo: a text or heading block whose
     * centre lies inside a photo drawn before it (pages draw later blocks on top).
     *
     * @param {Array<Object>} blocks - One page's blocks, in drawing order.
     * @returns {Map<Object, Array<Object>>} Photo block -> the text blocks on it.
     */
    function photoRiders(blocks) {
      const riders = new Map();
      blocks.forEach((t, ti) => {
        if ((t.type !== 'text' && t.type !== 'heading') || !t.content) return;
        const cx = t.x + t.w / 2, cy = t.y + t.h / 2;
        for (let i = ti - 1; i >= 0; i--) {
          const p = blocks[i];
          if (p.type === 'image' && p.src && cx >= p.x && cx <= p.x + p.w && cy >= p.y && cy <= p.y + p.h) {
            riders.set(p, [...(riders.get(p) || []), t]);
            break;
          }
        }
      });
      return riders;
    }

    /**
     * A photo for the reader with its overlay text and the text blocks on it,
     * laid out on a canvas of the photo's page size (scaled to fit later).
     *
     * @param {Object} photo - Image block.
     * @param {Array<Object>} riders - Text blocks on the photo, in drawing order.
     * @returns {string} A .reader-overlay figure.
     */
    function overlayFigureHTML(photo, riders) {
      const w = num(photo.w, 0), h = num(photo.h, 0);
      let inner = blockHTML({ ...photo, showBorder: false }, 0, 0, 100, 100);
      riders.forEach(t => {
        inner += blockHTML(t, (t.x - photo.x) / w * 100, (t.y - photo.y) / h * 100, t.w / w * 100, t.h / h * 100);
      });
      return `<figure class="reader-block reader-overlay" data-w="${w}" data-h="${h}">`
        + `<div class="reader-overlay-canvas magazine-layout" style="--mag-cw:${w}px;--mag-ch:${h}px;">${inner}</div></figure>`;
    }

    let pages = [];
    if (data.v === 3 && Array.isArray(data.pages) && data.pages.length) {
      pages = data.pages;
    } else if ((data.v === 2 || data.cw) && Array.isArray(data.blocks)) {
      pages = [data];
    } else if (Array.isArray(data) && data.length) {
      pages = [legacyPage(data)];  // v1: 캔버스 크기 없이 블록만 저장된 초기 형식
    } else { return; }

    if (!pages.length) return;

    /**
     * Build one slide's inner HTML: the page's original canvas (cw×ch px) with
     * its blocks absolutely positioned in percent, later scaled to the viewer
     * width by scaleSlides() so text shrinks uniformly (no clipping on mobile).
     *
     * @param {Object} page - Page data: cw, ch and blocks.
     * @returns {string} HTML for the slide.
     */
    function buildSlideHTML(page) {
      const cw = num(page.cw, 0) || 1200, ch = num(page.ch, 0) || 800;
      let html = `<div class="mag-fit" data-cw="${cw}" data-ch="${ch}">`;
      html += `<div class="magazine-layout" style="--mag-cw:${cw}px;--mag-ch:${ch}px;">`;
      (page.blocks || []).forEach(b => {
        html += blockHTML(b, b.x / cw * 100, b.y / ch * 100, b.w / cw * 100, b.h / ch * 100);
      });
      html += '</div></div>';
      return html;
    }

    /**
     * Build the reader (linear reading mode): every page's blocks stacked
     * full width, top-to-bottom then left-to-right, with a font size estimated
     * from each block's width (clamped to a readable range). A photo keeps its
     * overlay text and the text blocks laid on top of it (photoRiders()) as one
     * figure, drawn at its page size and scaled by scaleReaderOverlays(). Cards of
     * linked posts (type "postcard"; the server fills in their HTML) keep the
     * card's own type sizes.
     *
     * @returns {string} HTML for the reader.
     */
    function buildReaderHTML() {
      let html = '';
      pages.forEach((page, pi) => {
        const cw = num(page.cw, 0) || 1200;
        if (pi > 0) html += '<div class="reader-page-sep" aria-hidden="true"></div>';
        const riders = photoRiders(page.blocks || []);
        const onPhoto = new Set([...riders.values()].flat());
        const blocks = (page.blocks || []).filter(b => !onPhoto.has(b)).sort((a, b) => (a.y - b.y) || (a.x - b.x));
        blocks.forEach(b => {
          if (b.type === 'image' && b.src && (b.overlay || riders.has(b))) {
            html += overlayFigureHTML(b, riders.get(b) || []);
          } else if (b.type === 'image' && b.src) {
            html += `<figure class="reader-block"><img class="reader-img${filterClass(b.imgFilter)}" src="${escapeAttr(b.src)}"${sourceAttrs(b.src)}${sizeAttrs(b.src)} loading="lazy"></figure>`;
          } else if (b.type === 'spacer') {
            html += '<div class="reader-spacer"></div>';
          } else if (b.type === 'postcard' && b.content) {
            html += `<div class="reader-block reader-postcard">${htmlField(b.content)}</div>`;
          } else if (b.content) {
            const rel = Math.max(0.85, Math.min(1.9, (num(b.w, 0) || cw) / cw * 2.2));
            html += `<div class="reader-block reader-text${b.dropCap ? ' mag-dropcap' : ''}" style="--reader-fs:${rel.toFixed(2)}rem;">${htmlField(b.content)}</div>`;
          }
        });
      });
      return `<div class="mag-reader-inner">${html}</div>`;
    }

    // ── Build DOM ──────────────────────────────────────────
    const viewer = document.createElement('div');
    viewer.className = 'page-viewer';

    const track = document.createElement('div');
    track.className = 'page-track';

    // One slide per page; slides are grouped into views (one page, or a
    // two-page spread) by buildViews().
    const slides = pages.map(page => {
      const slide = document.createElement('div');
      slide.className = 'page-slide';
      slide.innerHTML = buildSlideHTML(page);
      return slide;
    });

    viewer.appendChild(track);
    root.appendChild(viewer);

    // Nav bar
    const navBar  = document.createElement('div'); navBar.className = 'page-nav-bar';
    const prevBtn = document.createElement('button'); prevBtn.className = 'page-nav-btn'; prevBtn.innerHTML = '&#8249;';
    prevBtn.type = 'button'; prevBtn.setAttribute('aria-label', '이전 쪽');
    const counter = document.createElement('div');   counter.className = 'page-counter';
    const nextBtn = document.createElement('button'); nextBtn.className = 'page-nav-btn'; nextBtn.innerHTML = '&#8250;';
    nextBtn.type = 'button'; nextBtn.setAttribute('aria-label', '다음 쪽');
    navBar.appendChild(prevBtn); navBar.appendChild(counter); navBar.appendChild(nextBtn);
    root.appendChild(navBar);

    // Dots
    const dotsBar = document.createElement('div'); dotsBar.className = 'page-dots';
    const dots = pages.map((_, i) => {
      const d = document.createElement('button');
      d.className = 'page-dot' + (i === 0 ? ' active' : '');
      d.type = 'button';
      d.setAttribute('aria-label', `${i + 1}쪽으로 이동`);
      d.addEventListener('click', () => goTo(viewOfPage(i)));
      dotsBar.appendChild(d);
      return d;
    });
    root.appendChild(dotsBar);

    // ── 읽기 모드 (모바일 가독성) ───────────────────────────
    const reader = document.createElement('div');
    reader.className = 'mag-reader';
    reader.innerHTML = buildReaderHTML();
    root.appendChild(reader);

    const modeToggle = document.createElement('button');
    modeToggle.type = 'button';
    modeToggle.className = 'mag-mode-toggle';

    /**
     * Label the mode toggle with the mode it switches to.
     *
     * @returns {void}
     */
    function syncToggleLabel() {
      modeToggle.innerHTML = root.classList.contains('reader-on')
        ? '<i class="bi bi-easel2"></i> 매거진 모드'
        : '<i class="bi bi-text-paragraph"></i> 읽기 모드';
    }
    modeToggle.addEventListener('click', () => {
      root.classList.toggle('reader-on');
      syncToggleLabel();
      // 매거진 페이지(고정 크기 블록)엔 두 언어가 다 들어가지 않으므로 마지막 한 언어로
      if (!root.classList.contains('reader-on') && document.documentElement.dataset.contentLang === 'both') {
        document.dispatchEvent(new CustomEvent('bilingual:set', { detail: { lang: lastSingleLang } }));
      }
      applyLayout();
    });

    // ── 이중 언어 글: '함께'는 읽기 모드에서 (static/js/bilingual.js 이벤트) ──
    let lastSingleLang = 'ko';
    document.addEventListener('bilingual:change', e => {
      const lang = e.detail.lang;
      if (lang !== 'both') { lastSingleLang = lang; return; }
      if (root.classList.contains('reader-on')) return;
      root.classList.add('reader-on');
      syncToggleLabel();
      applyLayout();
    });

    // ── 보기 옵션: 두 페이지(펼침면) · 전체 폭 ───────────────
    let spreadPref = readPref(PREF_SPREAD) === '1';
    let fullPref = readPref(PREF_FULL) === '1';
    const spreadToggle = makeOptionToggle('bi-book', '두 페이지', () => {
      spreadPref = !spreadPref;
      savePref(PREF_SPREAD, spreadPref);
      applyLayout();
    });
    const fullToggle = makeOptionToggle('bi-arrows-angle-expand', '전체 폭', () => {
      fullPref = !fullPref;
      savePref(PREF_FULL, fullPref);
      applyLayout();
    });

    const modeBar = document.createElement('div');
    modeBar.className = 'mag-mode-bar';
    modeBar.append(modeToggle, spreadToggle, fullToggle);
    root.insertBefore(modeBar, root.firstChild);

    // ── 페이지 목차: 각 페이지의 맨 위 제목 ─────────────────
    /**
     * Title of a page for the page list: the text of its topmost heading
     * block ({{ko||en}} pairs are left for bilingual.js to split).
     *
     * @param {{blocks: Array}} page - A page of the layout.
     * @returns {string} The heading's text, or "" when the page has none.
     */
    function pageTitle(page) {
      const heading = (page.blocks || [])
        .filter(b => b && b.type === 'heading' && typeof b.content === 'string')
        .sort((a, b) => (num(a.y, 0) - num(b.y, 0)) || (num(a.x, 0) - num(b.x, 0)))[0];
      if (!heading) return '';
      const parsed = new DOMParser().parseFromString(heading.content, 'text/html');
      parsed.body.querySelectorAll('br').forEach(br => br.replaceWith(' '));  // 줄바꿈은 띄어쓰기로
      return (parsed.body.textContent || '').replace(/\s+/g, ' ').trim();
    }

    /**
     * Go to a page from the page list: flip to it in magazine mode, scroll to
     * where it starts (below the sticky site navigation) in reading mode.
     *
     * @param {number} page - Page index.
     * @returns {void}
     */
    function openPage(page) {
      if (!root.classList.contains('reader-on')) { goTo(viewOfPage(page)); return; }
      const start = page === 0 ? reader : reader.querySelectorAll('.reader-page-sep')[page - 1];
      if (!start) return;
      const nav = document.querySelector('.site-nav');
      const top = start.getBoundingClientRect().top + window.scrollY - (nav ? nav.offsetHeight : 0) - TOC_SCROLL_GAP;
      window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
    }

    /**
     * Build the collapsed page list ("목차") shown under the mode bar: one
     * button per page with its number and title ("N쪽" without a heading).
     * Left out for a single page or when no page has a heading.
     *
     * @returns {HTMLButtonElement[]} The buttons by page index ([] when there is no list).
     */
    function buildPageToc() {
      const titles = pages.map(pageTitle);
      if (pages.length < 2 || !titles.some(Boolean)) return [];
      const toc = document.createElement('details');
      toc.className = 'mag-toc';
      const summary = document.createElement('summary');
      summary.textContent = `목차 · ${pages.length}쪽`;
      const list = document.createElement('ol');
      const buttons = titles.map((title, i) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'mag-toc-link';
        const number = document.createElement('span');
        number.className = 'mag-toc-num';
        number.textContent = String(i + 1);
        const label = document.createElement('span');
        label.textContent = title || `${i + 1}쪽`;
        button.append(number, label);
        button.addEventListener('click', () => openPage(i));
        const item = document.createElement('li');
        item.appendChild(button);
        list.appendChild(item);
        return button;
      });
      toc.append(summary, list);
      modeBar.after(toc);
      return buttons;
    }

    const tocButtons = buildPageToc();
    if (window.innerWidth < 640) root.classList.add('reader-on');  // 모바일 기본 읽기 모드
    syncToggleLabel();

    // ── State & transition ────────────────────────────────
    let views = [];    // page indices shown together: [[0], [1], …] or [[0, 1], [2, 3], …]
    let viewEls = [];  // one .page-view per entry of views
    let current = 0, animating = false;  // current is an index into views
    const HALF = 210; // ms for each half of the flip

    /**
     * Whether pages are shown as two-page spreads right now: the viewer asked
     * for it, there is more than one page and the screen is wide enough.
     *
     * @returns {boolean} True for spreads.
     */
    function spreadActive() {
      return spreadPref && pages.length > 1 && (root.clientWidth || window.innerWidth) >= SPREAD_MIN_WIDTH;
    }

    /**
     * Index of the view that shows a page.
     *
     * @param {number} page - Page index.
     * @returns {number} View index (0 when not found).
     */
    function viewOfPage(page) {
      return Math.max(0, views.findIndex(v => v.includes(page)));
    }

    /**
     * Regroup the slides into views (single pages or spreads of 1–2, 3–4, …)
     * and keep the given page on screen.
     *
     * @param {boolean} spread - Build two-page spreads.
     * @param {number} keepPage - Page index that should stay visible.
     * @returns {void}
     */
    function buildViews(spread, keepPage) {
      views = [];
      for (let i = 0; i < pages.length; i += spread ? 2 : 1) {
        views.push(spread && i + 1 < pages.length ? [i, i + 1] : [i]);
      }
      viewEls = views.map(v => {
        const el = document.createElement('div');
        el.className = 'page-view' + (v.length > 1 ? ' has-pair' : '');
        v.forEach(i => el.appendChild(slides[i]));
        return el;
      });
      track.replaceChildren(...viewEls);
      root.classList.toggle('spread-on', spread);
      current = viewOfPage(keepPage);
    }

    /**
     * Put one flip animation class on a view (or none), removing the others.
     *
     * @param {HTMLElement} el - A .page-view.
     * @param {?string} cls - Flip class to add, or null.
     * @returns {void}
     */
    function setFlip(el, cls) {
      el.classList.remove(...FLIP_CLASSES);
      if (cls) el.classList.add(cls);
    }

    /**
     * Sync the dots, page counter, page list and prev/next buttons with a view, and
     * announce the page with a `magazine:page` event ({ page, pages }) for
     * reading_position.js.
     *
     * @param {number} idx - View index.
     * @returns {void}
     */
    function syncNav(idx) {
      const shown = views[idx];
      dots.forEach((d, i) => d.classList.toggle('active', shown.includes(i)));
      const first = shown[0] + 1, last = shown[shown.length - 1] + 1;
      counter.textContent = `${first === last ? first : `${first}–${last}`} / ${pages.length}`;
      prevBtn.disabled = idx <= 0;
      nextBtn.disabled = idx >= views.length - 1;
      tocButtons.forEach((b, i) => {
        if (shown.includes(i)) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
      });
      document.dispatchEvent(new CustomEvent('magazine:page', { detail: { page: shown[0], pages: pages.length } }));
    }

    /**
     * Show only the view at idx, without animation, and sync the navigation.
     *
     * @param {number} idx - View index.
     * @returns {void}
     */
    function showImmediate(idx) {
      viewEls.forEach((el, i) => {
        el.hidden = i !== idx;
        setFlip(el, null);
      });
      syncNav(idx);
    }

    /**
     * Flip to another view: the current one turns away from the spine, then
     * the next one turns in (HALF ms each). Ignored while a flip is running or
     * when next is out of range.
     *
     * @param {number} next - Target view index.
     * @param {number} [dir] - 1 for forward, -1 for backward; derived from next when omitted.
     * @returns {void}
     */
    function goTo(next, dir) {
      if (animating || next === current) return;
      if (next < 0 || next >= views.length) return;
      if (dir === undefined) dir = next > current ? 1 : -1;
      animating = true;

      const outView = viewEls[current];
      const inView  = viewEls[next];

      // Show both for transition
      viewEls.forEach(el => { el.hidden = true; });
      outView.hidden = false;
      inView.hidden  = false;

      // Outgoing: flip away from spine
      setFlip(outView, dir > 0 ? 'flip-out-left' : 'flip-out-right');

      setTimeout(() => {
        outView.hidden = true;
        // Incoming: flip in from spine
        setFlip(inView, dir > 0 ? 'flip-in-right' : 'flip-in-left');

        setTimeout(() => {
          current = next;
          showImmediate(current);
          animating = false;
        }, HALF);
      }, HALF);

      // Update UI immediately
      syncNav(next);
    }

    /**
     * Show the view options that apply: spreads only in magazine mode, with
     * two or more pages, on a wide enough screen. Pressed state follows the
     * viewer's choices.
     *
     * @returns {void}
     */
    function syncOptionToggles() {
      spreadToggle.hidden = root.classList.contains('reader-on') || pages.length < 2
        || (root.clientWidth || window.innerWidth) < SPREAD_MIN_WIDTH;
      spreadToggle.setAttribute('aria-pressed', String(spreadPref));
      fullToggle.setAttribute('aria-pressed', String(fullPref));
    }

    /**
     * Apply the view options: regroup into spreads or single pages when that
     * changed (keeping the current page), set full width, and rescale.
     * Waits for a running flip to finish first.
     *
     * @returns {void}
     */
    function applyLayout() {
      if (animating) { setTimeout(applyLayout, HALF * 2 + 20); return; }
      const spread = spreadActive();
      if (!viewEls.length || spread !== root.classList.contains('spread-on')) {
        buildViews(spread, viewEls.length ? views[current][0] : 0);
        showImmediate(current);
      }
      root.classList.toggle('full-on', fullPref);
      syncOptionToggles();
      scaleSlides();
      scaleReaderOverlays();
      setReaderImageSizes();
    }

    /**
     * Turn straight to a page, without the flip (`magazine:goto` event from
     * reading_position.js). Ignored while a flip runs or for a page that
     * does not exist.
     *
     * @param {CustomEvent<{page: number}>} event - The request.
     * @returns {void}
     */
    function showRequestedPage(event) {
      const page = event.detail && Number(event.detail.page);
      if (animating || !viewEls.length || !Number.isInteger(page) || page < 0 || page >= pages.length) return;
      current = viewOfPage(page);
      showImmediate(current);
    }

    document.addEventListener('magazine:goto', showRequestedPage);
    prevBtn.addEventListener('click', () => goTo(current - 1, -1));
    nextBtn.addEventListener('click', () => goTo(current + 1,  1));

    document.addEventListener('keydown', e => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') goTo(current + 1,  1);
      if (e.key === 'ArrowLeft'  || e.key === 'ArrowUp')   goTo(current - 1, -1);
    });

    let tx = 0;
    viewer.addEventListener('touchstart', e => { tx = e.touches[0].clientX; }, { passive: true });
    viewer.addEventListener('touchend', e => {
      const dx = e.changedTouches[0].clientX - tx;
      if (Math.abs(dx) > 50) goTo(current + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
    });

    /**
     * Scale every page's original canvas uniformly to the width of its slot
     * (the viewer, or half of it for spreads), center canvases narrower than
     * the slot and size each .mag-fit to the scaled height. Pages are never
     * enlarged unless full width is on. Hidden slides use the same slot width.
     *
     * @returns {void}
     */
    function scaleSlides() {
      const w = viewer.clientWidth || viewer.offsetWidth || root.clientWidth;
      if (!w) return;
      const probe = root.classList.contains('spread-on') && viewEls[current]?.querySelector('.page-slide');
      const slotW = (probe && probe.clientWidth) || w;
      const paged = !root.classList.contains('reader-on');
      slides.forEach(slide => {
        const fit = slide.querySelector('.mag-fit');
        if (!fit) return;
        const cw = +fit.dataset.cw || 1200, ch = +fit.dataset.ch || 800;
        const scale = fullPref ? slotW / cw : Math.min(1, slotW / cw);
        const canvas = fit.querySelector('.magazine-layout');
        if (canvas) {
          canvas.style.transform = 'scale(' + scale + ')'; // conventions: allow (scale measured from the viewer width)
          // conventions: allow (centering offset measured from the viewer width)
          canvas.style.left = Math.max(0, (slotW - cw * scale) / 2) + 'px';   // 칸보다 좁은 캔버스는 가운데 정렬
        }
        fit.style.height = (ch * scale) + 'px'; // conventions: allow (scaled canvas height)
        // 사진: 그려지는 폭을 알렸으니, 매거진 모드에서는 넘기기 전에 미리 받아 둔다 (읽기 모드에서는 받지 않는다)
        setPhotoSizes(slide, scale);
        if (paged) slide.querySelectorAll('img.mag-block-img').forEach(img => { img.loading = 'eager'; });
      });
    }
    /**
     * Tell the browser how wide the reading mode's photos are drawn (the
     * reading column), so it takes the matching copy from their srcset.
     * Does nothing while the reading mode is hidden.
     *
     * @returns {void}
     */
    function setReaderImageSizes() {
      const column = reader.querySelector('.mag-reader-inner');
      const width = column ? column.clientWidth : 0;
      if (!width) return;
      reader.querySelectorAll('img.reader-img').forEach(img => { img.sizes = width + 'px'; });
    }

    /**
     * Scale each reader photo figure (photo + the text on it) from its page
     * size to the reading column's width and size the figure to match. The
     * photo's own overlay text is enlarged (--overlay-boost) so it never draws
     * below READER_OVERLAY_MIN_SCALE of its page size; text blocks laid on the
     * photo keep their exact scale because their boxes are fixed.
     * Skipped while the reader is hidden (its width is 0).
     *
     * @returns {void}
     */
    function scaleReaderOverlays() {
      reader.querySelectorAll('.reader-overlay').forEach(fig => {
        const w = +fig.dataset.w, h = +fig.dataset.h, fw = fig.clientWidth;
        if (!w || !fw) return;
        const s = fw / w;
        fig.querySelector('.reader-overlay-canvas').style.transform = `scale(${s})`; // conventions: allow (scale measured from the column width)
        fig.style.height = (h * s) + 'px'; // conventions: allow (scaled figure height)
        setPhotoSizes(fig, s);
        fig.style.setProperty('--overlay-boost', String(Math.max(1, READER_OVERLAY_MIN_SCALE / s))); // conventions: allow (CSS variable)
      });
    }

    applyLayout();
    let _rz;
    window.addEventListener('resize', () => { clearTimeout(_rz); _rz = setTimeout(applyLayout, 120); });
  }

  // 보기 옵션 (펼침면·전체 폭): 이 브라우저에만 기억하는 개인 설정
  const PREF_SPREAD = 'magViewer.spread';
  const PREF_FULL = 'magViewer.full';
  const SPREAD_MIN_WIDTH = 900;  // px; narrower screens always show one page
  const TOC_SCROLL_GAP = 12;     // px left above a page the page list scrolls to
  const FLIP_CLASSES = ['flip-out-left', 'flip-in-right', 'flip-out-right', 'flip-in-left'];
  // 사진 위 글씨(덧글씨)의 위치·띠 — 에디터 frontend/plugins/imageOverlay.js 와 같은 값
  const OVERLAY_POSITIONS = ['bottom', 'center', 'top'];
  const OVERLAY_TONES = ['band-dark', 'band-light', 'plain'];
  // 읽기 모드에서 사진 위 덧글씨가 페이지 크기 대비 이보다 작게 그려지지 않게 한다
  const READER_OVERLAY_MIN_SCALE = 0.75;
  // 사진 필터 — 에디터(frontend/board_*_tiptap.js FILTERS)와 같은 값 ('none' 은 클래스 없음)
  const IMG_FILTERS = ['bw', 'duotone'];
  const HEX_COLOR = /^#[0-9a-fA-F]{3,8}$/;
  // v1 레이아웃(캔버스 크기 없음)의 캔버스: 가장 아래 블록 밑 여백 (v2 에디터가 남기던 값)
  const LEGACY_BOTTOM_MARGIN = 40;
  const ATTR_ESCAPES = { '&': '&amp;', '"': '&quot;', '<': '&lt;', '>': '&gt;' };

  // content_blocks is the author's JSON. The server checks it too
  // (app/services/sanitize.py), but every value below is checked again where
  // it is written into markup, so a value of the wrong type or format can
  // never close an attribute or add one.

  /**
   * A stored value when it is a finite number, else a default.
   *
   * @param {*} value - Value from content_blocks.
   * @param {number} fallback - Used for anything that is not a finite number.
   * @returns {number} The number to write.
   */
  function num(value, fallback) {
    return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
  }

  /**
   * A page for the v1 format, a bare block array saved without a canvas size.
   * The canvas is sized to the blocks: the leftmost block's left margin is
   * repeated on the right, and LEGACY_BOTTOM_MARGIN px are left below the
   * lowest block (the editor of that time framed blocks the same way).
   *
   * @param {Array<*>} blocks - The saved array.
   * @returns {{cw: number, ch: number, blocks: Array<Object>}} The page; with
   *   no usable size, cw/ch are 0 and the viewer's default canvas is used.
   */
  function legacyPage(blocks) {
    const items = blocks.filter(b => b && typeof b === 'object');
    if (!items.length) return { cw: 0, ch: 0, blocks: items };
    const left = Math.max(0, Math.min(...items.map(b => num(b.x, 0))));
    const right = Math.max(...items.map(b => num(b.x, 0) + num(b.w, 0)));
    const bottom = Math.max(...items.map(b => num(b.y, 0) + num(b.h, 0)));
    return {
      cw: right + left > 0 ? right + left : 0,
      ch: bottom > 0 ? bottom + LEGACY_BOTTOM_MARGIN : 0,
      blocks: items,
    };
  }

  /**
   * A block's border colour when it is a #hex colour, else black.
   *
   * @param {*} value - Value from content_blocks.
   * @returns {string} A #hex colour.
   */
  function borderColor(value) {
    return typeof value === 'string' && HEX_COLOR.test(value) ? value : '#000000';
  }

  /**
   * The class suffix for a photo filter the editor offers.
   *
   * @param {*} value - Filter name from content_blocks.
   * @returns {string} " mag-filter-<name>", or "" for none or an unknown name.
   */
  function filterClass(value) {
    return IMG_FILTERS.includes(value) ? ` mag-filter-${value}` : '';
  }

  /**
   * Escape a value for a double-quoted HTML attribute.
   *
   * @param {*} value - Value from content_blocks.
   * @returns {string} The value as text with &, ", < and > escaped.
   */
  function escapeAttr(value) {
    return String(value).replace(/[&"<>]/g, c => ATTR_ESCAPES[c]);
  }

  /**
   * A block's HTML field (text or overlay), sanitized by the server; anything
   * that is not a string (which the browser would turn into markup) is dropped.
   *
   * @param {*} value - Value from content_blocks.
   * @returns {string} The HTML, or "".
   */
  function htmlField(value) {
    return typeof value === 'string' ? value : '';
  }

  /**
   * Read a saved viewer preference.
   *
   * @param {string} key - localStorage key.
   * @returns {?string} The stored value, or null when unset or storage is unavailable.
   */
  function readPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
  }

  /**
   * Save a viewer preference as "1" or "0" (best effort).
   *
   * @param {string} key - localStorage key.
   * @param {boolean} on - The setting.
   * @returns {void}
   */
  function savePref(key, on) {
    try { localStorage.setItem(key, on ? '1' : '0'); } catch { /* storage unavailable: the choice lasts for this page only */ }
  }

  /**
   * Build a pressed/unpressed option button for the mode bar.
   *
   * @param {string} icon - Bootstrap Icons class (e.g. "bi-book").
   * @param {string} label - Visible label.
   * @param {function(): void} onClick - Called after a click.
   * @returns {HTMLButtonElement} The button (aria-pressed is set by the caller).
   */
  function makeOptionToggle(icon, label, onClick) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'mag-mode-toggle mag-option-toggle';
    btn.innerHTML = `<i class="bi ${icon}" aria-hidden="true"></i> ${label}`;
    btn.addEventListener('click', onClick);
    return btn;
  }

  /**
   * Ask for the layout name before "save as layout template" submits,
   * prefilled with the hidden name field; cancelling the prompt cancels the
   * submit. The prompt text comes from the form's data-name-prompt.
   *
   * @returns {void}
   */
  function bindLayoutTemplateForm() {
    const form = document.querySelector('[data-layout-template-form]');
    if (!form) return;
    form.addEventListener('submit', (event) => {
      const n = prompt(form.dataset.namePrompt, form.querySelector('[name=name]').value);
      if (n === null) { event.preventDefault(); return; }
      form.querySelector('[name=name]').value = n;
    });
  }

  /**
   * Hide the body's first element when it is an <h1> (it repeats the page
   * title) in posts rendered as HTML instead of content blocks.
   *
   * @returns {void}
   */
  function hideDuplicateTitle() {
    const content = document.querySelector('.magazine-content .markdown-content');
    if (content) {
      const firstEl = content.firstElementChild;
      if (firstEl && firstEl.tagName === 'H1') {
        firstEl.hidden = true;
      }
    }
  }

  initPageViewer();
  bindLayoutTemplateForm();
  document.addEventListener('DOMContentLoaded', hideDuplicateTitle);
})();
