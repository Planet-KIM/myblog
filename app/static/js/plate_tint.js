/**
 * @file Plate tint: colour the frame behind an uncropped image like the image's edges.
 * Loaded by every page that shows post cards or showcase images on a plate
 * (templates/index.html, board_list_writer.html, blog_home.html, search.html,
 * tags_feed.html).
 * Pairs with the .plate rules in static/css/post_card.css, which read --plate-bg.
 */

/**
 * Colour each [data-plate] frame like the edges of its image.
 *
 * Card and showcase images are shown whole (object-fit: contain), so a frame of a different
 * shape leaves bars around them. When the four corners of the image share one
 * colour (a cover graphic, a diagram on white), the frame takes that colour
 * and the bars disappear into the picture; photos with busy edges keep the
 * default plate. Cross-origin images taint the canvas and are skipped.
 *
 * @returns {void}
 */
(function setupPlateTint() {
  const CORNERS = 4;            // one pixel is read from each corner of the image
  const CORNER_INSET = 2;       // px in from the corner, past any anti-aliased edge
  const MAX_CORNER_SPREAD = 36; // corners further apart than this (per channel) = busy edge

  const canvas = document.createElement('canvas');
  canvas.width = CORNERS;
  canvas.height = 1;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return;

  /**
   * Average the four corner pixels of a loaded image, if they agree.
   *
   * Each corner is read at the image's own resolution. Shrinking the whole
   * image first would blend nearby content (axis labels, a title) into the
   * corners and leave the plate a shade off the image's real background.
   *
   * @param {HTMLImageElement} img - A loaded, same-origin image.
   * @returns {?number[]} [r, g, b] of the edge, or null for busy or transparent edges.
   */
  function edgeColour(img) {
    const inset = Math.min(CORNER_INSET, Math.floor(Math.min(img.naturalWidth, img.naturalHeight) / 4));
    const right = img.naturalWidth - 1 - inset;
    const bottom = img.naturalHeight - 1 - inset;
    ctx.clearRect(0, 0, CORNERS, 1);
    [[inset, inset], [right, inset], [inset, bottom], [right, bottom]]
      .forEach(([x, y], i) => ctx.drawImage(img, x, y, 1, 1, i, 0, 1, 1));
    const data = ctx.getImageData(0, 0, CORNERS, 1).data;
    const corners = Array.from({ length: CORNERS }, (_unused, i) => data.subarray(i * 4, i * 4 + 4));
    if (corners.some((px) => px[3] < 250)) return null;
    const rgb = [0, 1, 2].map((c) => corners.map((px) => px[c]));
    if (rgb.some((values) => Math.max(...values) - Math.min(...values) > MAX_CORNER_SPREAD)) return null;
    return rgb.map((values) => Math.round(values.reduce((sum, v) => sum + v, 0) / values.length));
  }

  /**
   * Hand over an image whose pixels can be addressed by the file's own size.
   *
   * An image chosen from a srcset reports its size in layout pixels (the file's
   * width divided by its density), so its corners cannot be found on it. The
   * file it shows is opened again on its own, which the browser serves from
   * its cache, and that copy is read instead.
   *
   * @param {HTMLImageElement} img - A loaded image.
   * @param {function(HTMLImageElement): void} use - Called with the image to read.
   * @returns {void}
   */
  function withPixelSource(img, use) {
    if (!img.srcset || !img.currentSrc) { use(img); return; }
    const file = new Image();
    file.addEventListener('load', () => use(file), { once: true });
    file.src = img.currentSrc;
  }

  /**
   * Set --plate-bg on the image's [data-plate] frame from its edge colour.
   *
   * @param {HTMLImageElement} img - An image inside a [data-plate] frame.
   * @returns {void}
   */
  function tint(img) {
    const plate = img.closest('[data-plate]');
    if (!plate || !img.naturalWidth) return;
    withPixelSource(img, (source) => {
      try {
        const colour = edgeColour(source);
        if (colour) plate.style.setProperty('--plate-bg', `rgb(${colour.join(', ')})`); // conventions: allow (CSS variable)
      } catch (_error) {
        // cross-origin image: the canvas is tainted, keep the default plate
      }
    });
  }

  /**
   * Tint the frame of an image that has just loaded.
   *
   * @param {Event} event - A load event seen while it travels down to its target.
   * @returns {void}
   */
  function onImageLoad(event) {
    if (event.target instanceof HTMLImageElement) tint(event.target);
  }

  // load does not bubble, so it is caught on the way down. This also covers
  // images added after this script ran (the archive list reloads in place).
  document.addEventListener('load', onImageLoad, true);
  document.querySelectorAll('[data-plate] img').forEach((img) => {
    if (img.complete) tint(img);
  });
})();
