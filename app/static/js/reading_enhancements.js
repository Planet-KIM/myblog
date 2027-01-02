/**
 * @file Reading helpers on post pages (_reading_enhancements.html), as
 * progressive enhancement: the body still shows if this fails.
 *   - Table of contents built from the h2/h3 headings of .article-content
 *     (Markdown posts only, when there are at least 3), inserted before it.
 *     The server draws the same box in the page (_post_toc.html, marked
 *     data-server-toc) so the article does not move when this runs late; the
 *     box built here takes its place.
 *     Bilingual headings (already split by bilingual.js) keep both languages,
 *     so the language switch changes the table of contents too.
 *     On wide screens the stylesheet turns it into a rail beside the article
 *     that follows the scroll; on narrow ones a strip under the menu shows
 *     the title of the section being read and opens the same list. The
 *     section being read is marked (li.is-active, sections above it
 *     li.is-read) and a click on a link scrolls to its heading.
 *   - Code-block header (language label + copy button) around every <pre> in
 *     .article-content and .magazine-content.
 * Sets window.__skipCodeCopy so app.js doesn't add its generic copy button too.
 *
 * Load it WITHOUT defer where the partial is included: it works on the
 * content parsed so far (the article, or the magazine viewer built just
 * before it). TOC styles: reading_enhancements.css; code-block styles:
 * writer-journey.css (.code-block).
 */
(function initReadingEnhancements() {
  window.__skipCodeCopy = true;   // app.js 의 범용 복사 버튼과 중복 방지

  // The page's own <article>: post markup cannot add one (sanitize.py drops
  // the tag), so a block in a post body that copies the class is not taken
  // for the article.
  var article = document.querySelector('article.article-content');

  /**
   * Text of a heading without the elements matching a selector (used to read
   * one language of a bilingual heading: drop .bi-en for Korean, .bi-ko for
   * English, and the .bi-fold toggle either way).
   *
   * @param {Element} h - The heading.
   * @param {string} drop - Selector of the elements to leave out.
   * @returns {string} Trimmed text.
   */
  function textWithout(h, drop) {
    var copy = h.cloneNode(true);
    copy.querySelectorAll(drop).forEach(function (el) { el.remove(); });
    return (copy.textContent || '').trim();
  }

  /**
   * Make an element with a class and, optionally, text.
   *
   * @param {string} tag - Tag name.
   * @param {string} className - Class attribute ('' for none).
   * @param {string} [text] - Text content.
   * @returns {HTMLElement} The element.
   */
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /**
   * The label of a TOC link: the heading text, or both languages of a
   * bilingual heading (so the language switch applies to it too).
   *
   * @param {Element} h - The heading.
   * @param {string} text - Its Korean (or only) text.
   * @param {boolean} bilingual - Whether the heading holds a .bi-pair.
   * @returns {Node} A text node or a .bi-pair span.
   */
  function tocLabel(h, text, bilingual) {
    if (!bilingual) return document.createTextNode(text);
    var pair = el('span', 'bi-pair');
    var ko = el('span', 'bi-ko', text);
    var en = el('span', 'bi-en', textWithout(h, '.bi-ko, .bi-fold'));
    ko.lang = 'ko';
    en.lang = 'en';
    pair.append(ko, en);
    return pair;
  }

  /**
   * A heading listed in the table of contents.
   *
   * @typedef {Object} TocSection
   * @property {Element} heading - The h2/h3.
   * @property {string} text - Its Korean (or only) text.
   * @property {boolean} bilingual - Whether the heading holds a .bi-pair.
   * @property {Array<{item: HTMLElement, link: HTMLAnchorElement}>} views -
   *   Its <li> and link in every list built for it (box/rail, strip).
   */

  /**
   * List the h2/h3 headings that have text, giving each one without an id an
   * id made from its text.
   *
   * @param {NodeList} heads - The article's h2/h3 headings.
   * @returns {TocSection[]} Sections in document order (views still empty).
   */
  function collectSections(heads) {
    var used = {};
    var sections = [];
    heads.forEach(function (h, i) {
      // 이중 언어 제목(bilingual.js 가 만든 .bi-pair)은 한국어로 앵커를 만들고 두 언어를 함께 담는다
      var bilingual = !!h.querySelector('.bi-pair');
      var text = bilingual ? textWithout(h, '.bi-en, .bi-fold') : (h.textContent || '').trim();
      if (!text) return;
      var slug = text.toLowerCase().replace(/[^\w가-힣]+/g, '-').replace(/^-+|-+$/g, '') || ('section-' + i);
      if (used[slug]) slug = slug + '-' + i;
      used[slug] = true;
      if (!h.id) h.id = slug;
      sections.push({ heading: h, text: text, bilingual: bilingual, views: [] });
    });
    return sections;
  }

  /**
   * Build one list of links to the sections and record each <li>/link pair in
   * its section's views. Built with DOM APIs only: heading ids and text come
   * from the post body and are set as attribute values and text, never parsed
   * as HTML.
   *
   * @param {TocSection[]} sections - The sections to list.
   * @returns {HTMLUListElement} The list.
   */
  function buildList(sections) {
    var list = document.createElement('ul');
    sections.forEach(function (section) {
      var link = el('a', '');
      link.setAttribute('href', '#' + section.heading.id);
      link.appendChild(tocLabel(section.heading, section.text, section.bilingual));
      var item = el('li', section.heading.tagName === 'H3' ? 'lvl-3' : '');
      item.appendChild(link);
      list.appendChild(item);
      section.views.push({ item: item, link: link });
    });
    return list;
  }

  /**
   * Build the table of contents: the box above the article, which the
   * stylesheet turns into the rail on wide screens.
   *
   * @param {TocSection[]} sections - The sections to list.
   * @returns {{toc: HTMLElement, panel: HTMLElement}} The nav.post-toc and the
   *   panel inside it that holds the list (the part that sticks and scrolls
   *   in the rail).
   */
  function buildToc(sections) {
    var toc = el('nav', 'post-toc');
    toc.setAttribute('aria-label', '목차');
    var panel = el('div', 'post-toc-panel');
    panel.append(el('div', 'post-toc-title', '목차'), buildList(sections));
    toc.appendChild(panel);
    return { toc: toc, panel: panel };
  }

  /**
   * Build the strip shown under the menu on narrow screens: a button with the
   * title of the section being read and a line that fills as the article is
   * read, and a drawer with the list of sections that the button opens.
   *
   * @param {TocSection[]} sections - The sections to list.
   * @returns {{strip: HTMLElement, bar: HTMLElement, toggle: HTMLButtonElement, label: HTMLElement, drawer: HTMLElement}}
   *   The .post-toc-strip and its parts. The bar starts hidden (nothing is
   *   being read yet) and the drawer closed.
   */
  function buildStrip(sections) {
    var strip = el('div', 'post-toc-strip');
    var bar = el('div', 'post-toc-strip-bar');
    var toggle = el('button', 'post-toc-strip-toggle');
    var label = el('span', 'post-toc-strip-label');
    var drawer = el('nav', 'post-toc-strip-list');
    var listIcon = el('i', 'bi bi-list-ul');
    var chevron = el('i', 'bi bi-chevron-down post-toc-strip-chevron');
    listIcon.setAttribute('aria-hidden', 'true');
    chevron.setAttribute('aria-hidden', 'true');
    toggle.type = 'button';
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-controls', 'post-toc-strip-list');
    toggle.setAttribute('aria-label', '목차 열기');
    toggle.append(listIcon, label, chevron);
    drawer.id = 'post-toc-strip-list';
    drawer.setAttribute('aria-label', '목차');
    drawer.hidden = true;
    drawer.appendChild(buildList(sections));
    bar.hidden = true;
    bar.append(toggle, el('div', 'post-toc-strip-progress'), drawer);
    strip.appendChild(bar);
    return { strip: strip, bar: bar, toggle: toggle, label: label, drawer: drawer };
  }

  // A heading counts as reached once its top is above the read line: a quarter
  // of the viewport, but never less than the px the sticky menu and the
  // headings' scroll-margin-top take up (markdown-rendering.css; more under
  // the strip, see placeStrip).
  var READ_LINE_RATIO = 0.25;
  var READ_LINE_MIN_PX = 140;
  // Room a heading keeps above it under the strip: the bar plus its gaps.
  var STRIP_ROOM_PX = 64;
  // Top of a heading scrolled to on a narrow screen, set by placeStrip.
  var headingOffset = 0;

  /**
   * The read line: the distance from the top of the window above which a
   * heading counts as reached.
   *
   * @returns {number} Pixels from the top of the viewport.
   */
  function readLine() {
    return Math.max(READ_LINE_MIN_PX, headingOffset + 12, window.innerHeight * READ_LINE_RATIO);
  }

  /**
   * Index of the section being read: the last heading whose top is above the
   * read line.
   *
   * @param {TocSection[]} sections - Sections in document order.
   * @returns {number} Index into sections, or -1 above the first heading.
   */
  function currentSection(sections) {
    var line = readLine();
    var current = -1;
    for (var i = 0; i < sections.length; i++) {
      if (sections[i].heading.getBoundingClientRect().top > line) break;
      current = i;
    }
    return current;
  }

  /**
   * How much of the article has been read: 0 when its top reaches the read
   * line, 1 when its end reaches the bottom of the window.
   *
   * @param {Element} body - The article.
   * @returns {number} A fraction between 0 and 1.
   */
  function articleProgress(body) {
    var line = readLine();
    var box = body.getBoundingClientRect();
    var distance = box.height - (window.innerHeight - line);
    if (distance <= 0) return box.top <= line ? 1 : 0;
    return Math.min(1, Math.max(0, (line - box.top) / distance));
  }

  /**
   * Scroll a list container (the rail's panel or the strip's drawer, which
   * scroll on their own when taller than their room) just enough to show an
   * item. Does nothing when the container does not scroll.
   *
   * @param {HTMLElement} box - The scrolling container.
   * @param {HTMLElement} item - The <li> to show.
   * @returns {void}
   */
  function revealItem(box, item) {
    if (box.scrollHeight <= box.clientHeight) return;
    var top = item.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
    var bottom = top + item.offsetHeight;
    if (top < box.scrollTop) box.scrollTop = top;
    else if (bottom > box.scrollTop + box.clientHeight) box.scrollTop = bottom - box.clientHeight;
  }

  /**
   * Keep the table of contents in step with the scroll position: mark the
   * section being read (li.is-active, aria-current on its link) and the ones
   * above it (li.is-read) in every list, and tell the surfaces. Checked at
   * most once per animation frame.
   *
   * @param {Element} body - The article.
   * @param {TocSection[]} sections - Sections in document order.
   * @param {Array<{onSection?: function(number): void, onProgress?: function(number): void}>} surfaces -
   *   What shows the position. onSection gets the index of the section being
   *   read (-1 above the first) when it changes; onProgress gets the fraction
   *   of the article read on every check.
   * @returns {void}
   */
  function trackReading(body, sections, surfaces) {
    var shown = null;      // 아직 한 번도 표시하지 않음 (-1 은 "첫 제목 위")
    var queued = false;

    /** Report the progress, and the section being read when it changed. */
    function update() {
      queued = false;
      var progress = articleProgress(body);
      surfaces.forEach(function (surface) { if (surface.onProgress) surface.onProgress(progress); });
      var current = currentSection(sections);
      if (current === shown) return;
      shown = current;
      sections.forEach(function (section, i) {
        section.views.forEach(function (view) {
          view.item.classList.toggle('is-read', i < current);
          view.item.classList.toggle('is-active', i === current);
          if (i === current) view.link.setAttribute('aria-current', 'location');
          else view.link.removeAttribute('aria-current');
        });
      });
      surfaces.forEach(function (surface) { if (surface.onSection) surface.onSection(current); });
    }

    /** Ask for one update on the next frame. */
    function schedule() {
      if (queued) return;
      queued = true;
      window.requestAnimationFrame(update);
    }

    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    window.addEventListener('load', schedule);   // 이미지가 실리면 제목 위치가 바뀐다
    update();
  }

  /**
   * Make the section links inside a container scroll to their heading
   * (smoothly unless the OS asks for reduced motion), put the anchor in the
   * address bar like a normal link and move keyboard focus to the heading.
   *
   * @param {HTMLElement} container - Element holding a list from buildList.
   * @param {TocSection[]} sections - The listed sections.
   * @returns {void}
   */
  function linkToHeadings(container, sections) {
    container.addEventListener('click', function (event) {
      var link = event.target.closest('a');
      var section = link && sections.find(function (s) {
        return s.views.some(function (view) { return view.link === link; });
      });
      // 새 탭 열기 등 수식 키를 누른 클릭은 브라우저에 맡긴다
      if (!section || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      section.heading.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
      if (window.location.hash !== link.hash) window.history.pushState(null, '', link.getAttribute('href'));
      if (!section.heading.hasAttribute('tabindex')) section.heading.setAttribute('tabindex', '-1');
      section.heading.focus({ preventScroll: true });
    });
  }

  /**
   * Keep the strip right under the sticky menu and tell the stylesheet how
   * much room a heading needs above it there (--toc-strip-top on the strip,
   * --toc-heading-offset on its host). Follows the menu's height, which
   * changes when the mobile menu opens.
   *
   * @param {HTMLElement} strip - The .post-toc-strip.
   * @param {HTMLElement} host - The element the article and strip sit in.
   * @returns {void}
   */
  function placeStrip(strip, host) {
    var menu = document.querySelector('.site-nav');

    /** Measure the menu and set both properties. */
    function place() {
      var menuHeight = menu ? Math.round(menu.getBoundingClientRect().height) : 0;
      headingOffset = menuHeight + STRIP_ROOM_PX;
      strip.style.setProperty('--toc-strip-top', menuHeight + 'px');            // conventions: allow (measured menu height)
      host.style.setProperty('--toc-heading-offset', headingOffset + 'px');     // conventions: allow (measured menu height)
    }

    place();
    window.addEventListener('resize', place);
    if (menu && 'ResizeObserver' in window) new ResizeObserver(place).observe(menu);
  }

  /**
   * Wire the strip: the button opens and closes the drawer; Escape, a click
   * outside and a click on a section link close it.
   *
   * @param {{strip: HTMLElement, bar: HTMLElement, toggle: HTMLButtonElement, label: HTMLElement, drawer: HTMLElement}} parts -
   *   The strip from buildStrip.
   * @param {function(): void} onOpen - Called after the drawer opens.
   * @returns {{close: function(): void}} close() shuts the drawer.
   */
  function wireStrip(parts, onOpen) {
    /**
     * Open or close the drawer.
     *
     * @param {boolean} open - Whether the drawer should be open.
     */
    function setOpen(open) {
      parts.drawer.hidden = !open;
      parts.toggle.setAttribute('aria-expanded', String(open));
      parts.toggle.setAttribute('aria-label', open ? '목차 닫기' : '목차 열기');
      if (open) onOpen();
    }

    parts.toggle.addEventListener('click', function () { setOpen(parts.drawer.hidden); });
    parts.drawer.addEventListener('click', function (event) {
      if (event.target.closest('a')) setOpen(false);
    });
    document.addEventListener('click', function (event) {
      if (!parts.drawer.hidden && !parts.bar.contains(event.target)) setOpen(false);
    });
    document.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape' || parts.drawer.hidden) return;
      setOpen(false);
      parts.toggle.focus();
    });
    return { close: function () { setOpen(false); } };
  }

  /**
   * The table of contents the server drew in the page, if it is still there.
   *
   * @param {Element} host - The article's parent (.article-body).
   * @returns {Element|null} The nav.post-toc[data-server-toc], or null.
   */
  function servedToc(host) {
    return host.querySelector(':scope > nav.post-toc[data-server-toc]');
  }

  /**
   * Add the table of contents (box/rail) and the strip to the article and
   * keep both in step with the scroll position.
   *
   * @param {Element} body - The article.
   * @param {TocSection[]} sections - Its sections (at least one).
   * @returns {void}
   */
  function addTableOfContents(body, sections) {
    var host = body.parentNode;
    var box = buildToc(sections);
    var strip = buildStrip(sections);
    var railViews = sections.map(function (section) { return section.views[0]; });
    var stripViews = sections.map(function (section) { return section.views[1]; });
    var reading = -1;

    var served = servedToc(host);
    if (served) served.replaceWith(box.toc);
    else host.insertBefore(box.toc, body);
    host.insertBefore(strip.strip, box.toc);
    placeStrip(strip.strip, host);
    var drawer = wireStrip(strip, function () {
      if (reading >= 0) revealItem(strip.drawer, stripViews[reading].item);
    });

    trackReading(body, sections, [
      { onSection: function (current) { if (current >= 0) revealItem(box.panel, railViews[current].item); } },
      {
        onSection: function (current) {
          reading = current;
          strip.bar.hidden = current < 0;
          if (current < 0) { drawer.close(); return; }
          // 링크의 내용을 그대로 옮긴다 (이중 언어 제목은 두 언어를 함께)
          strip.label.replaceChildren.apply(strip.label, Array.prototype.map.call(
            stripViews[current].link.childNodes, function (node) { return node.cloneNode(true); }
          ));
        },
        onProgress: function (fraction) {
          strip.bar.style.setProperty('--toc-progress', fraction.toFixed(4));   // conventions: allow (runtime reading progress)
        }
      }
    ]);
    linkToHeadings(box.toc, sections);
    linkToHeadings(strip.drawer, sections);
  }

  // ── 목차 (h2/h3) — 제목이 3개 이상일 때만 ──
  if (article) {
    var heads = article.querySelectorAll('h2, h3');
    var sections = heads.length >= 3 ? collectSections(heads) : [];
    if (sections.length) {
      addTableOfContents(article, sections);
    } else {
      // 서버는 목차를 그렸는데 여기서는 만들 제목이 없다: 남은 상자를 치운다
      var leftover = servedToc(article.parentNode);
      if (leftover) leftover.remove();
    }
  }

  // ── 코드블록: 언어 라벨 + 복사 버튼 헤더 ──
  /**
   * Language label for a code block: data-language on the <pre>, else the
   * language-* class of its <code>; "code" when unknown or plaintext.
   *
   * @param {HTMLPreElement} pre - The code block.
   * @returns {string} Label text.
   */
  function langOf(pre) {
    var lang = pre.getAttribute('data-language') || '';
    var code = pre.querySelector('code');
    if (!lang && code) {
      var m = (code.className || '').match(/language-([\w+#-]+)/);
      if (m) lang = m[1];
    }
    return lang && lang !== 'plaintext' ? lang : 'code';
  }

  document.querySelectorAll('.article-content pre, .magazine-content pre').forEach(function (pre) {
    if (pre.parentElement && pre.parentElement.classList.contains('code-block')) return;
    var block = document.createElement('div');
    block.className = 'code-block';
    var head = document.createElement('div');
    head.className = 'code-block-head';
    var label = document.createElement('span');
    label.textContent = langOf(pre);
    head.appendChild(label);

    if (navigator.clipboard) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'code-copy-btn';
      btn.setAttribute('aria-label', '코드 복사');
      btn.innerHTML = '<i class="bi bi-clipboard" aria-hidden="true"></i><span>복사</span>';
      btn.addEventListener('click', function () {
        navigator.clipboard.writeText(pre.innerText).then(function () {
          btn.classList.add('copied');
          btn.innerHTML = '<i class="bi bi-check2" aria-hidden="true"></i><span>복사됨</span>';
          setTimeout(() => {
            btn.classList.remove('copied');
            btn.innerHTML = '<i class="bi bi-clipboard" aria-hidden="true"></i><span>복사</span>';
          }, 1500);
        }).catch(function () {});
      });
      head.appendChild(btn);
    }

    pre.parentNode.insertBefore(block, pre);
    block.appendChild(head);
    block.appendChild(pre);
  });
})();
