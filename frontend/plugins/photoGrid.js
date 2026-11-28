/**
 * @file frontend/plugins/photoGrid.js — Add several photos to a magazine page
 * at once, laid out as a grid of image blocks.
 *
 * The photos go below the page's lowest block, in rows of two or three. Every
 * photo in a row gets the same height and a width in proportion to its own
 * aspect ratio, so a row fills the content width exactly and no photo is
 * cropped. Empty image blocks are placed first and filled in as the uploads
 * finish, so the page shows where each photo will land.
 *
 * The layout functions are pure; `addPhotoGrid` does the work through a host
 * object supplied by the editor (board_new_tiptap.js, board_edit_tiptap.js),
 * so this module holds no editor state.
 */

/** Most photos taken from one pick, drop or paste; the rest are ignored. */
export const MAX_PHOTOS = 12;
/** Space between photos in the grid, in page units. */
export const PHOTO_GAP = 16;
/** Side margin used when the page has no block to align with. */
const DEFAULT_MARGIN = 40;
/** Narrowest content width the grid is laid out in. */
const MIN_CONTENT_WIDTH = 200;
/** Aspect ratio (width / height) assumed for a photo that cannot be measured. */
const FALLBACK_ASPECT = 1.5;
/** Uploads sent at the same time. */
const PARALLEL_UPLOADS = 3;

/**
 * Keep the image files of a pick, drop or paste, up to MAX_PHOTOS.
 *
 * @param {?Iterable<File>} files - A FileList or array of files.
 * @returns {File[]} The image files, in their original order.
 */
export function imageFiles(files) {
  return Array.from(files || []).filter((file) => file.type.startsWith('image/')).slice(0, MAX_PHOTOS);
}

/**
 * Split a number of photos into rows of two or three (one photo is a row of
 * its own). Rows of two come first, so the larger photos open the grid.
 *
 * @param {number} count - Number of photos.
 * @returns {number[]} Photos per row, e.g. 5 -> [2, 3], 7 -> [2, 2, 3].
 */
export function rowSizes(count) {
  if (count <= 0) return [];
  if (count === 1) return [1];
  const twos = (3 - (count % 3)) % 3;
  const threes = (count - twos * 2) / 3;
  return [...Array(twos).fill(2), ...Array(threes).fill(3)];
}

/**
 * The horizontal band the page's content sits in: from the smallest left edge
 * of a block that does not touch the page edge, mirrored on the right.
 *
 * @param {Array<{x: number}>} blocks - The page's blocks.
 * @param {number} pageWidth - Width of the page.
 * @returns {{x: number, width: number}} Left edge and width for new content.
 */
export function contentBand(blocks, pageWidth) {
  const insets = blocks.map((block) => block.x).filter((x) => x > 0 && x < pageWidth / 4);
  const margin = insets.length ? Math.min(...insets) : DEFAULT_MARGIN;
  return { x: margin, width: Math.max(MIN_CONTENT_WIDTH, pageWidth - margin * 2) };
}

/**
 * Place photos in justified rows.
 *
 * @param {number[]} aspects - Width / height of each photo, in order.
 * @param {{x: number, y: number, width: number}} box - Left edge, top and
 *   width of the area to fill.
 * @param {number} [gap] - Space between photos and between rows.
 * @returns {Array<{x: number, y: number, w: number, h: number}>} One rectangle
 *   per photo, in order, in whole units.
 */
export function gridRects(aspects, box, gap = PHOTO_GAP) {
  const rects = [];
  let index = 0;
  let y = box.y;
  rowSizes(aspects.length).forEach((size) => {
    const row = aspects.slice(index, index + size);
    const free = box.width - gap * (size - 1);
    const height = Math.round(free / row.reduce((sum, aspect) => sum + aspect, 0));
    let x = box.x;
    row.forEach((aspect, i) => {
      // The last photo takes what is left, so rounding never leaves a gap at the right edge.
      const w = i === size - 1 ? box.x + box.width - x : Math.round(height * aspect);
      rects.push({ x, y, w, h: height });
      x += w + gap;
    });
    index += size;
    y += height + gap;
  });
  return rects;
}

/**
 * Measure a photo's aspect ratio as the browser will show it (EXIF rotation
 * applied), without uploading it.
 *
 * @param {File} file - An image file.
 * @returns {Promise<number>} Width / height; FALLBACK_ASPECT when the file
 *   cannot be decoded here.
 */
export function measureAspect(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    /**
     * Release the object URL and report the ratio.
     *
     * @param {number} aspect - Ratio to resolve with.
     * @returns {void}
     */
    const finish = (aspect) => { URL.revokeObjectURL(url); resolve(aspect); };
    img.addEventListener('load', () => finish(img.naturalHeight ? img.naturalWidth / img.naturalHeight : FALLBACK_ASPECT));
    img.addEventListener('error', () => finish(FALLBACK_ASPECT));
    img.src = url;
  });
}

/**
 * Ask the user for image files with the system file dialog.
 *
 * @returns {Promise<File[]>} The chosen image files (see imageFiles). Never
 *   resolves when the dialog is cancelled.
 */
export function pickPhotos() {
  return new Promise((resolve) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/*';
    input.multiple = true;
    input.addEventListener('change', () => resolve(imageFiles(input.files)));
    input.click();
  });
}

/**
 * Run an async task over a list, a few at a time.
 *
 * @param {Array} items - Items to process.
 * @param {number} limit - Tasks running at once.
 * @param {function(*, number): Promise<void>} task - Called with each item and its index.
 * @returns {Promise<void>} Resolves when every task has settled.
 */
async function runLimited(items, limit, task) {
  let next = 0;
  /**
   * Take items off the list until none are left.
   *
   * @returns {Promise<void>}
   */
  async function worker() {
    while (next < items.length) {
      const index = next++;
      await task(items[index], index);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
}

/**
 * Add photos to the current page as a grid of image blocks and upload them.
 *
 * @param {File[]} files - Image files (see imageFiles).
 * @param {Object} host - The editor's side of the work.
 * @param {function(): Array<Object>} host.getBlocks - Blocks of the current page.
 * @param {function(): number} host.pageWidth - Width of the current page.
 * @param {function(): number} host.nextY - Top for new content on the page.
 * @param {function(string, Object): Object} host.addBlock - Creates a block and returns its record.
 * @param {function(Object): void} host.refreshBlock - Re-renders a block from its record.
 * @param {function(File): Promise<string>} host.uploadImage - Uploads a file and returns its URL.
 * @param {function(): void} host.done - Called once when all uploads have settled.
 * @param {function(string): void} host.notify - Shows an error message to the user.
 * @returns {Promise<number>} How many photos were uploaded.
 */
export async function addPhotoGrid(files, host) {
  if (!files.length) return 0;
  const aspects = await Promise.all(files.map(measureAspect));
  const band = contentBand(host.getBlocks(), host.pageWidth());
  const rects = gridRects(aspects, { x: band.x, y: host.nextY(), width: band.width });
  const placed = rects.map((rect) => host.addBlock('image', rect));

  let uploaded = 0;
  await runLimited(files, PARALLEL_UPLOADS, async (file, index) => {
    const block = placed[index];
    try {
      block.src = await host.uploadImage(file);
    } catch (e) {
      return; // the block stays an empty drop zone the user can fill by hand
    }
    uploaded += 1;
    // Redraw only while the block is still on the page being edited: after a
    // page switch the page is drawn from its records, and a deleted block is gone.
    if (host.getBlocks().includes(block)) host.refreshBlock(block);
  });

  const failed = files.length - uploaded;
  if (failed) host.notify(`사진 ${failed}장을 올리지 못했습니다. 빈 칸을 눌러 다시 올려 주세요.`);
  host.done();
  return uploaded;
}

/**
 * Let image files be dropped anywhere on the page canvas.
 *
 * Drops on an empty image block's own drop zone are left to that block.
 *
 * @param {HTMLElement} canvas - The page canvas.
 * @param {string} ownDropZone - Selector of the per-block drop zones.
 * @param {function(File[]): void} onPhotos - Called with the dropped image files.
 * @returns {void}
 */
export function initCanvasPhotoDrop(canvas, ownDropZone, onPhotos) {
  /**
   * Whether a drag carries files and is not over a block's own drop zone.
   *
   * @param {DragEvent} event - A drag event on the canvas.
   * @returns {boolean} True when the canvas should take the drop.
   */
  const takes = (event) => Array.from(event.dataTransfer?.types || []).includes('Files')
    && !event.target.closest(ownDropZone);
  canvas.addEventListener('dragover', (event) => { if (takes(event)) event.preventDefault(); });
  canvas.addEventListener('drop', (event) => {
    if (!takes(event)) return;
    event.preventDefault();
    const files = imageFiles(event.dataTransfer.files);
    if (files.length) onPhotos(files);
  });
}
