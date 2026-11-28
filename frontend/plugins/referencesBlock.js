/**
 * @file frontend/plugins/referencesBlock.js — 참고문헌 blocks for the magazine
 * (TipTap) editors: a block of type "refs" whose `refText` is the author's
 * source (a "# heading" line, "key: reference" lines, BibTeX entries).
 *
 * The block shows the list as the server renders it (POST
 * /board/references/preview: source order, labelled by key so the author can
 * see what to cite) and keeps that HTML in block.content. In body text the
 * author writes [@key]; the post page numbers citations and lists in order of
 * citation when it is shown (app/services/citations.py).
 *
 * The body reuses the timeline block's markup (.fb-tl-render and .fb-tl-src),
 * so the editors' shared "edit source" header button toggles it.
 */

/** Height of a new reference block, in page units (the editor gives it the full content width). */
export const REFERENCES_HEIGHT = 220;
/** Source a new reference block starts with. */
export const REFERENCES_SAMPLE = [
  '# 참고 문헌',
  'lecun1998: Y. LeCun, L. Bottou, Y. Bengio, P. Haffner. Gradient-Based Learning Applied to Document Recognition. Proceedings of the IEEE, 1998.',
  'key2: 저자. 제목. 학회 또는 저널, 연도.',
].join('\n');
/** Tooltip of the toolbar button that adds the block. */
export const REFERENCES_TIP = '참고문헌 (본문에 [@키] 로 인용하면 번호가 자동으로 매겨집니다)';
/** Tooltip of the block's "edit source" header button. */
export const REFERENCES_EDIT_TIP = '참고문헌 편집';
/** Wait after the last keystroke before the preview is refreshed. */
const PREVIEW_DELAY_MS = 500;
const PLACEHOLDER = '# 참고 문헌\n키: 저자. 제목. 학회, 연도.\n@article{키, author = {…}, title = {…}, journal = {…}, year = {…}}\n\n본문에는 [@키] 또는 [@키1; @키2] 로 적습니다.';

/**
 * Ask the server to render a reference source.
 *
 * @param {string} text - The block's source.
 * @returns {Promise<string>} Sanitized list HTML.
 * @throws {Error} When the request fails (the source is too long, or the user is logged out).
 */
export async function fetchReferencesPreview(text) {
  const body = new FormData();
  body.append('text', text);
  const resp = await fetch('/board/references/preview', { method: 'POST', body, credentials: 'same-origin' });
  // A redirect means the session ended and the reply is the login page, not a list.
  if (!resp.ok || resp.redirected) throw new Error(`references preview failed: ${resp.status}`);
  return resp.text();
}

/**
 * Fill a reference block's body: the rendered list and its hidden source
 * textarea. Typing in the textarea updates block.refText at once and the
 * rendered list shortly after.
 *
 * @param {HTMLElement} body - The block's .fb-body.
 * @param {Object} block - The reference block (refText, content).
 * @returns {void}
 */
export function renderReferencesBody(body, block) {
  body.classList.add('fb-body-timeline');
  const render = document.createElement('div');
  render.className = 'fb-tl-render';
  render.innerHTML = block.content || '';
  const source = document.createElement('textarea');
  source.className = 'fb-tl-src fb-tl-src-block';
  source.value = block.refText || '';
  source.spellcheck = false;
  source.placeholder = PLACEHOLDER;
  source.hidden = true;

  let timer = null;
  let latest = 0;
  /**
   * Fetch the preview for the current source; a slower, older reply never
   * replaces a newer one, and a failed request keeps the list shown.
   *
   * @returns {Promise<void>}
   */
  async function refresh() {
    const request = ++latest;
    try {
      const html = await fetchReferencesPreview(block.refText || '');
      if (request !== latest) return;
      block.content = html;
      render.innerHTML = html;
    } catch { /* keep the last preview */ }
  }

  source.addEventListener('mousedown', (event) => event.stopPropagation());
  source.addEventListener('input', () => {
    block.refText = source.value;
    clearTimeout(timer);
    timer = setTimeout(refresh, PREVIEW_DELAY_MS);
  });
  body.appendChild(render);
  body.appendChild(source);
  if (block.refText) refresh();
}
