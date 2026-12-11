/* OBVERSE Interactive Lookbook & Real Django Cart Integration */
(function () {
  'use strict';

  const looksNode = document.getElementById('obverse-looks-data');
  const cartNode = document.getElementById('obverse-cart-data');
  const appEl = document.getElementById('app');
  if (!looksNode || !appEl) return;

  const LOOKS = JSON.parse(looksNode.textContent || '[]');
  let CART = cartNode ? JSON.parse(cartNode.textContent || '{}') : { items: [], total_quantity: 0 };

  if (!LOOKS.length) return;

  const URLS = {
    cartSummary: appEl.dataset.cartSummaryUrl || '/cart/api/summary/',
    cartAdd: appEl.dataset.cartAddUrl || '/cart/api/add/',
    cartUpdatePrefix: appEl.dataset.cartUpdatePrefix || '/cart/api/update/',
    cartRemovePrefix: appEl.dataset.cartRemovePrefix || '/cart/api/remove/',
    checkout: appEl.dataset.checkoutUrl || '/orders/checkout/',
  };

  const EASE = 'cubic-bezier(.77,0,.18,1)';
  const OUT = 'cubic-bezier(.16,1,.3,1)';
  const EXIT = 'cubic-bezier(.7,0,.84,0)';
  const TRANSITION_MS = 1150;
  const REC_MODE = new URLSearchParams(window.location.search).has('rec');

  // Currency config: primary prices from Django are Toman (integer).
  // 1 USD = 10,000 TMN reference for live multi-currency preview.
  const CURRENCIES = {
    TMN: { symbol: 'تومان', rateFromToman: 1, decimals: 0 },
    USD: { symbol: '$', rateFromToman: 1 / 10000, decimals: 2 },
    EUR: { symbol: '€', rateFromToman: 0.92 / 10000, decimals: 2 },
    GBP: { symbol: '£', rateFromToman: 0.79 / 10000, decimals: 2 },
    JPY: { symbol: '¥', rateFromToman: 151 / 10000, decimals: 0 },
  };

  let currentCurrency = 'TMN';
  let currentIndex = 0;
  let busy = false;
  let wheelLockedUntil = 0;
  let lastTouchTime = 0;
  let activeLayer = null;
  let qvState = { lookIdx: 0, itemIdx: 0, colorIdx: 0, size: null };
  let lastBagQty = CART.total_quantity || 0;

  // DOM refs
  const loaderEl = document.getElementById('loader');
  const loaderCountEl = document.getElementById('loaderCount');
  const stageEl = document.getElementById('stage');
  const wordmarkEl = document.getElementById('wordmark');
  const layersEl = document.getElementById('layers');
  const seamEl = document.getElementById('seam');
  const seamLabelEl = document.getElementById('seamLabel');
  const zoomLensEl = document.getElementById('zoomLens');
  const zoomImgEl = document.getElementById('zoomImg');

  const reel1El = document.getElementById('reel1');
  const reel2El = document.getElementById('reel2');
  const progressFillEl = document.getElementById('progressFill');
  const dotsEl = document.getElementById('dots');

  const infoCollabEl = document.getElementById('infoCollab');
  const infoSeasonEl = document.getElementById('infoSeason');
  const infoCountEl = document.getElementById('infoCount');
  const infoSizesEl = document.getElementById('infoSizes');
  const infoTotalEl = document.getElementById('infoTotal');
  const collabMarkEl = document.getElementById('collabMark');
  const addLookBtn = document.getElementById('addLookBtn');

  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  const fsBtn = document.getElementById('fsBtn');
  const fsLabelEl = document.getElementById('fsLabel');
  const currWrapEl = document.getElementById('currWrap');
  const currBtn = document.getElementById('currBtn');
  const currCodeEl = document.getElementById('currCode');
  const currMenuEl = document.getElementById('currMenu');

  const bagBtn = document.getElementById('bagBtn');
  const bagCountEl = document.getElementById('bagCount');
  const bagHeadEl = document.getElementById('bagHead');
  const bagDrawerEl = document.getElementById('bagDrawer');
  const bagCloseBtn = document.getElementById('bagClose');
  const bagItemsEl = document.getElementById('bagItems');
  const bagSubtotalEl = document.getElementById('bagSubtotal');
  const bagShippingEl = document.getElementById('bagShipping');
  const bagTotalEl = document.getElementById('bagTotal');
  const bagCheckoutBtn = document.getElementById('bagCheckoutBtn');

  const qvDrawerEl = document.getElementById('qvDrawer');
  const qvCloseBtn = document.getElementById('qvClose');
  const qvHeaderEl = document.getElementById('qvHeader');
  const qvCloseupEl = document.getElementById('qvCloseup');
  const qvImgEl = document.getElementById('qvImg');
  const qvCodeEl = document.getElementById('qvCode');
  const qvNameEl = document.getElementById('qvName');
  const qvPriceEl = document.getElementById('qvPrice');
  const qvDescEl = document.getElementById('qvDesc');
  const qvColorNameEl = document.getElementById('qvColorName');
  const qvSwatchesEl = document.getElementById('qvSwatches');
  const qvSizeGuideLabelEl = document.getElementById('qvSizeGuideLabel');
  const qvSizeGridEl = document.getElementById('qvSizeGrid');
  const qvSizeGuideBoxEl = document.getElementById('qvSizeGuideBox');
  const qvAddBtn = document.getElementById('qvAddBtn');
  const qvAddTextEl = document.getElementById('qvAddText');
  const qvCompEl = document.getElementById('qvComp');
  const qvFitEl = document.getElementById('qvFit');
  const qvDetailLinkEl = document.getElementById('qvDetailLink');

  const searchBtn = document.getElementById('searchBtn');
  const searchOverlayEl = document.getElementById('searchOverlay');
  const searchCloseBtn = document.getElementById('searchClose');
  const searchInputEl = document.getElementById('searchInput');
  const searchCounterEl = document.getElementById('searchCounter');
  const searchGridEl = document.getElementById('searchGrid');

  const indexBtn = document.getElementById('indexBtn');
  const indexOverlayEl = document.getElementById('indexOverlay');
  const indexCloseBtn = document.getElementById('indexClose');
  const indexGridEl = document.getElementById('indexGrid');

  const scrimEl = document.getElementById('scrim');
  const toastEl = document.getElementById('toast');
  const toastTextEl = document.getElementById('toastText');
  const cursorEl = document.getElementById('cursor');
  const cursorLabelEl = document.getElementById('cursorLabel');

  if (REC_MODE) {
    document.body.classList.add('rec-mode');
  }

  // ── Helpers ──
  function toPersianDigits(val) {
    return String(val ?? '').replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[Number(d)]);
  }

  function toLatinDigits(val) {
    return String(val ?? '').replace(/[۰-۹]/g, (d) =>
      String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d))
    );
  }

  function getCsrfToken() {
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input && input.value) return input.value;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function formatRawAmount(amountInCurr, currCode) {
    const cfg = CURRENCIES[currCode] || CURRENCIES.TMN;
    if (currCode === 'TMN') {
      return `${Math.round(amountInCurr).toLocaleString('fa-IR')} تومان`;
    }
    const formatted = amountInCurr.toLocaleString('en-US', {
      minimumFractionDigits: cfg.decimals,
      maximumFractionDigits: cfg.decimals,
    });
    return `${cfg.symbol}${formatted}`;
  }

  function formatPrice(tomanAmount, currCode = currentCurrency) {
    const cfg = CURRENCIES[currCode] || CURRENCIES.TMN;
    const converted = (Number(tomanAmount) || 0) * cfg.rateFromToman;
    return formatRawAmount(converted, currCode);
  }

  let toastTimer = null;
  function showToast(text) {
    toastTextEl.textContent = text;
    toastEl.classList.add('is-show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastEl.classList.remove('is-show');
    }, 2200);
  }

  async function postJson(url, bodyObj = {}) {
    const res = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCsrfToken(),
      },
      credentials: 'same-origin',
      body: JSON.stringify(bodyObj),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.error || 'خطا در ارتباط با سرور');
    }
    return data;
  }

  // ── Crop helper ──
  function buildCropImg(imageUrl, x, y, z, extraScale = 1) {
    const img = document.createElement('img');
    img.src = imageUrl;
    img.alt = '';
    img.style.width = `${z * 100}%`;
    const tx = -x * 100;
    const ty = -y * 100;
    img.style.transform = `translate(${tx}%, ${ty}%) scale(${extraScale})`;
    return img;
  }

  function buildFullImg(imageUrl) {
    const img = document.createElement('img');
    img.src = imageUrl;
    img.alt = '';
    img.className = 'is-full-photo';
    return img;
  }

  function updateCropImg(imgEl, imageUrl, x, y, z) {
    imgEl.src = imageUrl;
    imgEl.style.width = `${z * 100}%`;
    imgEl.style.transform = `translate(${-x * 100}%, ${-y * 100}%)`;
  }

  function resolveItemVisual(item, colorIdx, variant, lookImageUrl) {
    const color =
      (item.colors && (item.colors[colorIdx] || item.colors[0])) || {};
    const explicitUrl = (variant && variant.image_url) || color.image_url || '';
    if (explicitUrl) {
      return { url: explicitUrl, isLookCrop: false };
    }
    return { url: lookImageUrl, isLookCrop: true };
  }

  // ── Wordmark ──
  function renderWordmarkChars(text) {
    wordmarkEl.innerHTML = '';
    for (const ch of text) {
      const span = document.createElement('span');
      span.className = 'wm-char' + (ch === '×' ? ' is-x' : '');
      const i = document.createElement('i');
      i.textContent = ch === ' ' ? '\u00A0' : ch;
      span.appendChild(i);
      wordmarkEl.appendChild(span);
    }
    fitWordmark();
  }

  function fitWordmark() {
    wordmarkEl.style.fontSize = '';
    const maxRatio = document.body.classList.contains('fs') ? 1.25 : 0.94;
    const maxW = window.innerWidth * maxRatio;
    const curW = wordmarkEl.scrollWidth;
    if (curW > maxW && curW > 0) {
      const computed = parseFloat(getComputedStyle(wordmarkEl).fontSize);
      const scaled = Math.floor(computed * (maxW / curW));
      wordmarkEl.style.fontSize = `${Math.max(36, scaled)}px`;
    }
  }

  function animateWordmarkOut(dir) {
    const chars = Array.from(wordmarkEl.querySelectorAll('.wm-char > i'));
    const targetY = dir > 0 ? '-105%' : '105%';
    return Promise.all(
      chars.map((el, i) =>
        el
          .animate([{ transform: 'translateY(0)' }, { transform: `translateY(${targetY})` }], {
            duration: 520,
            delay: i * 18,
            easing: EXIT,
            fill: 'forwards',
          })
          .finished.catch(() => {})
      )
    );
  }

  function animateWordmarkIn(text, dir, staggerMs = 28) {
    renderWordmarkChars(text);
    const chars = Array.from(wordmarkEl.querySelectorAll('.wm-char > i'));
    const startY = dir > 0 ? '105%' : '-105%';
    chars.forEach((el, i) => {
      el.animate([{ transform: `translateY(${startY})` }, { transform: 'translateY(0)' }], {
        duration: 900,
        delay: i * staggerMs,
        easing: OUT,
        fill: 'both',
      });
    });
  }

  // ── Figure & Layer Geometry ──
  function computeGeometry(look, imgEl = null) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const isPhone = vw <= 640;
    const isTiny = vw <= 380;
    const [x0, y0, x1, y1] = look.box;

    const targetSubjH = vh * (isPhone ? 0.54 : 0.8);
    const feetY = vh * (isPhone ? 0.69 : 0.905);
    const maxSubjW = vw * (isPhone ? 0.6 : 0.5);

    const naturalRatio =
      imgEl && imgEl.naturalWidth > 0 && imgEl.naturalHeight > 0
        ? imgEl.naturalWidth / imgEl.naturalHeight
        : null;
    const imgRatio = naturalRatio || look.aspect_ratio || 1744 / 2336;
    let imgH = targetSubjH / (y1 - y0);
    let imgW = imgH * imgRatio;

    const subjW = imgW * (x1 - x0);
    if (subjW > maxSubjW) {
      const scale = maxSubjW / subjW;
      imgH *= scale;
      imgW *= scale;
    }

    const subjCenterFracX = (x0 + x1) / 2;
    const imgLeft = vw * 0.5 - imgW * subjCenterFracX;
    const imgTop = feetY - imgH * y1;

    return {
      vw,
      vh,
      isPhone,
      isTiny,
      imgLeft,
      imgTop,
      imgW,
      imgH,
      subjW: imgW * (x1 - x0),
      subjH: imgH * (y1 - y0),
      subjLeft: imgLeft + imgW * x0,
      subjTop: imgTop + imgH * y0,
      feetY,
    };
  }

  function createLayer(lookIdx) {
    const look = LOOKS[lookIdx];
    const layer = document.createElement('div');
    layer.className = 'layer';
    layer.dataset.lookIdx = String(lookIdx);

    const fig = document.createElement('div');
    fig.className = 'fig';

    const figIn = document.createElement('div');
    figIn.className = 'fig-in';

    const shadow = document.createElement('div');
    shadow.className = 'floor-shadow';

    const img = document.createElement('img');
    img.className = 'fig-img';
    img.src = look.image_url;
    img.alt = look.collab;

    const hit = document.createElement('div');
    hit.className = 'hit';
    hit.dataset.cursor = 'نگه‌دارید · زوم';

    figIn.appendChild(shadow);
    figIn.appendChild(img);
    figIn.appendChild(hit);

    const hotspots = [];
    look.items.forEach((item, itemIdx) => {
      const hs = createHotspot(lookIdx, itemIdx, item);
      hotspots.push(hs);
      figIn.appendChild(hs.el);
    });

    fig.appendChild(figIn);
    layer.appendChild(fig);

    const ctx = { lookIdx, layer, fig, figIn, shadow, img, hit, hotspots };
    img.addEventListener('load', () => {
      if (ctx.layer.isConnected) {
        layoutLayer(ctx);
      }
    });
    layoutLayer(ctx);
    attachZoomListeners(hit, ctx);
    return ctx;
  }

  function layoutLayer(ctx) {
    const look = LOOKS[ctx.lookIdx];
    const g = computeGeometry(look, ctx.img);
    ctx.geom = g;

    ctx.img.style.left = `${g.imgLeft}px`;
    ctx.img.style.top = `${g.imgTop}px`;
    ctx.img.style.width = `${g.imgW}px`;
    ctx.img.style.height = `${g.imgH}px`;

    ctx.shadow.style.left = `${g.vw * 0.5}px`;
    ctx.shadow.style.top = `${g.feetY}px`;
    ctx.shadow.style.width = `${g.subjW * 1.25}px`;
    ctx.shadow.style.height = `${g.subjW * 1.25 * 0.16}px`;

    ctx.hit.style.left = `${g.subjLeft}px`;
    ctx.hit.style.top = `${g.subjTop}px`;
    ctx.hit.style.width = `${g.subjW}px`;
    ctx.hit.style.height = `${g.subjH}px`;

    const baseTagWidth = g.isTiny ? 146 : (g.isPhone ? 156 : 186);
    const tagOffset = g.isPhone ? 22 : 40;
    const margin = 12;
    const navEl = document.querySelector('.nav');
    const infoEl = document.getElementById('infoBox');
    const navRect = navEl ? navEl.getBoundingClientRect() : { bottom: 60 };
    const infoRect = infoEl ? infoEl.getBoundingClientRect() : null;
    const topSafeY = Math.max(navRect.bottom + 10, g.isPhone ? 128 : 72);
    const placedBoxes = [];

    ctx.hotspots.forEach((hs) => {
      const isTouchOpen = hs.el.classList.contains('is-touch-open');
      const tagWidth = isTouchOpen ? Math.min(204, g.vw - 32) : baseTagWidth;
      const px = g.imgLeft + g.imgW * hs.item.x;
      const py = g.imgTop + g.imgH * hs.item.y;
      hs.el.style.left = `${px}px`;
      hs.el.style.top = `${py}px`;

      let side = hs.item.side || 'left';
      const rightSpace = g.vw - margin - (px + tagOffset);
      const leftSpace = (px - tagOffset) - margin;
      const rightFits = rightSpace >= tagWidth;
      const leftFits = leftSpace >= tagWidth;

      if (side === 'right' && !rightFits && leftFits) side = 'left';
      else if (side === 'left' && !leftFits && rightFits) side = 'right';
      else if (!rightFits && !leftFits) {
        side = rightSpace >= leftSpace ? 'right' : 'left';
      }

      hs.el.classList.toggle('side-left', side === 'left');
      hs.el.classList.toggle('side-right', side === 'right');

      // Horizontal clamp strictly inside viewport margins (even when expanded on touch)
      const tagLeft = side === 'right' ? px + tagOffset : px - tagOffset - tagWidth;
      let dx = 0;
      if (tagLeft < margin) {
        dx = margin - tagLeft;
      } else if (tagLeft + tagWidth > g.vw - margin) {
        dx = (g.vw - margin) - (tagLeft + tagWidth);
      }
      const finalLeft = tagLeft + dx;
      const finalRight = finalLeft + tagWidth;

      // Vertical collision avoidance against top nav, info block, and earlier tags
      const sizeRowsCount = Math.max(1, Math.ceil(getItemSizes(hs.item).length / 4));
      const extraRowH = (sizeRowsCount - 1) * (g.isPhone ? 46 : 31);
      const tagHeight = (g.isPhone ? 104 : 114) + extraRowH;
      const tagTop = py - 24;
      let dy = 0;

      if (
        infoRect &&
        infoRect.width > 0 &&
        infoRect.height > 0 &&
        finalRight > infoRect.left - 8 &&
        finalLeft < infoRect.right + 8 &&
        tagTop + tagHeight > infoRect.top - 14
      ) {
        dy = (infoRect.top - 14) - (tagTop + tagHeight);
      } else if (tagTop + tagHeight > g.vh - margin) {
        dy = (g.vh - margin) - (tagTop + tagHeight);
      }

      placedBoxes.forEach((box) => {
        const horizOverlap = finalRight > box.left - 6 && finalLeft < box.right + 6;
        const curTop = tagTop + dy;
        const curBottom = curTop + tagHeight;
        if (horizOverlap && curBottom > box.top - 8 && curTop < box.bottom + 8) {
          dy = box.top - 8 - (tagTop + tagHeight);
        }
      });

      if (tagTop + dy < topSafeY) {
        dy = topSafeY - tagTop;
      }

      const finalTop = tagTop + dy;
      placedBoxes.push({
        left: finalLeft,
        right: finalRight,
        top: finalTop,
        bottom: finalTop + tagHeight,
      });

      hs.tag.style.transform = `translate3d(${Math.round(dx)}px, ${Math.round(dy)}px, 0)`;
    });
  }

  function createHotspot(lookIdx, itemIdx, item) {
    const el = document.createElement('div');
    el.className = `hotspot side-${item.side || 'left'}`;
    el.dataset.lookIdx = String(lookIdx);
    el.dataset.itemIdx = String(itemIdx);

    const dot = document.createElement('div');
    dot.className = 'hs-dot';

    const leg = document.createElement('div');
    leg.className = 'hs-leg';

    const tag = document.createElement('div');
    tag.className = 'hs-tag';
    tag.dataset.cursor = 'نمایش سریع';
    tag.setAttribute('role', 'button');
    tag.setAttribute('tabindex', '0');

    const nameSpan = document.createElement('span');
    nameSpan.className = 'hs-name';
    nameSpan.dir = 'rtl';
    nameSpan.textContent = item.name;

    const priceSpan = document.createElement('span');
    priceSpan.className = 'hs-price';
    priceSpan.dataset.priceToman = String(item.price);
    priceSpan.textContent = formatPrice(item.price);

    const caret = document.createElement('span');
    caret.className = 'hs-caret';
    caret.textContent = '▸';

    const sizesRow = document.createElement('div');
    sizesRow.className = 'hs-sizes';

    const sizes = getItemSizes(item);
    sizesRow.style.gridTemplateColumns = `repeat(${Math.min(Math.max(sizes.length, 1), 4)}, 1fr)`;
    sizes.forEach((sz) => {
      const resolved = findVariantForSizeAcrossColors(item, sz);
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'hs-size';
      chip.textContent = sz;
      if (!resolved) {
        chip.disabled = true;
        chip.dataset.cursor = 'ناموجود';
      } else {
        const { variant, colorIdx } = resolved;
        chip.dataset.cursor = `افزودن ${sz}`;
        chip.addEventListener('click', (e) => {
          e.stopPropagation();
          const visual = resolveItemVisual(item, colorIdx, variant, LOOKS[lookIdx].image_url);
          addVariantToCart(variant.id, 1, tag, visual.url, item, sz, true, visual.isLookCrop);
          if (e.pointerType === 'touch' || Date.now() - lastTouchTime < 800) {
            el.classList.remove('is-open', 'is-touch-open');
            if (activeLayer) layoutLayer(activeLayer);
          }
        });
      }
      sizesRow.appendChild(chip);
    });

    tag.appendChild(nameSpan);
    tag.appendChild(priceSpan);
    tag.appendChild(caret);
    tag.appendChild(sizesRow);

    el.appendChild(dot);
    el.appendChild(leg);
    el.appendChild(tag);

    el.addEventListener('pointerenter', (e) => {
      if (e.pointerType === 'touch' || Date.now() - lastTouchTime < 800) return;
      document.querySelectorAll('.hotspot.is-open').forEach((other) => {
        if (other !== el) other.classList.remove('is-open', 'is-touch-open');
      });
      el.classList.remove('is-touch-open');
      el.classList.add('is-open');
    });

    el.addEventListener('pointerleave', (e) => {
      if (e.pointerType === 'touch' || Date.now() - lastTouchTime < 800) return;
      el.classList.remove('is-open', 'is-touch-open');
    });

    tag.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'touch') {
        lastTouchTime = Date.now();
      } else {
        lastTouchTime = 0;
      }
    });

    tag.addEventListener('click', (e) => {
      if (e.target.closest('.hs-size')) return;
      const isTouchTap = e.pointerType === 'touch' || Date.now() - lastTouchTime < 800;
      if (isTouchTap && !el.classList.contains('is-open')) {
        e.preventDefault();
        e.stopPropagation();
        document.querySelectorAll('.hotspot.is-open').forEach((other) => {
          if (other !== el) other.classList.remove('is-open', 'is-touch-open');
        });
        el.classList.add('is-open', 'is-touch-open');
        if (activeLayer) layoutLayer(activeLayer);
        return;
      }
      openQuickView(lookIdx, itemIdx);
    });

    tag.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        openQuickView(lookIdx, itemIdx);
      }
    });

    return { el, dot, leg, tag, nameSpan, priceSpan, item };
  }

  function animateHotspotsIn(ctx, baseDelay = 0) {
    ctx.hotspots.forEach((hs, idx) => {
      const d = baseDelay + idx * 140;
      const isRight = hs.el.classList.contains('side-right');
      const clipFrom = isRight ? 'inset(0 100% 0 0)' : 'inset(0 0 0 100%)';
      const slideX = isRight ? '-14px' : '14px';

      hs.dot.animate(
        [
          { transform: 'translate(-50%,-50%) scale(0)' },
          { transform: 'translate(-50%,-50%) scale(1.25)', offset: 0.6 },
          { transform: 'translate(-50%,-50%) scale(1)' },
        ],
        { duration: 620, delay: d, easing: OUT, fill: 'both' }
      );
      hs.leg.animate([{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], {
        duration: 500,
        delay: d + 180,
        easing: OUT,
        fill: 'both',
      });
      hs.tag.animate([{ clipPath: clipFrom }, { clipPath: 'inset(0 0 0 0)' }], {
        duration: 800,
        delay: d + 320,
        easing: EASE,
        fill: 'both',
      });
      hs.nameSpan.animate(
        [
          { transform: `translateX(${slideX})`, opacity: 0 },
          { transform: 'translateX(0)', opacity: 1 },
        ],
        { duration: 900, delay: d + 380, easing: OUT, fill: 'both' }
      );
      hs.priceSpan.animate(
        [
          { transform: `translateX(${slideX})`, opacity: 0 },
          { transform: 'translateX(0)', opacity: 1 },
        ],
        { duration: 900, delay: d + 440, easing: OUT, fill: 'both' }
      );
    });
  }

  function animateHotspotsOut(ctx) {
    ctx.hotspots.forEach((hs) => {
      const isRight = hs.el.classList.contains('side-right');
      const clipTo = isRight ? 'inset(0 100% 0 0)' : 'inset(0 0 0 100%)';
      hs.tag.animate([{ clipPath: 'inset(0 0 0 0)' }, { clipPath: clipTo }], {
        duration: 320,
        easing: EXIT,
        fill: 'forwards',
      });
      hs.leg.animate([{ transform: 'scaleX(1)' }, { transform: 'scaleX(0)' }], {
        duration: 260,
        delay: 60,
        easing: EXIT,
        fill: 'forwards',
      });
      hs.dot.animate(
        [
          { transform: 'translate(-50%,-50%) scale(1)' },
          { transform: 'translate(-50%,-50%) scale(0)' },
        ],
        { duration: 240, delay: 100, easing: EXIT, fill: 'forwards' }
      );
    });
  }

  // ── Chrome Updates ──
  function updateCounter(idx) {
    const n = idx + 1;
    const d1 = Math.floor(n / 10);
    const d2 = n % 10;
    reel1El.style.transform = `translateY(-${d1}em)`;
    reel2El.style.transform = `translateY(-${d2}em)`;
    progressFillEl.style.transform = `scaleX(${n / LOOKS.length})`;

    dotsEl.querySelectorAll('.dot-btn').forEach((btn, i) => {
      btn.classList.toggle('is-active', i === idx);
    });
  }

  function renderInfoText(look) {
    infoCollabEl.textContent = look.collab_fa || look.collab;
    infoSeasonEl.innerHTML = `فصل: <span class="ltr-iso" dir="ltr">${look.season || 'AW26'}</span>`;
    infoCountEl.textContent = `${toPersianDigits(look.items.length)} آیتم در این استایل`;
    const allSizes = new Set();
    look.items.forEach((it) => it.sizes.forEach((s) => allSizes.add(s)));
    infoSizesEl.innerHTML = `سایزها: <span class="ltr-iso" dir="ltr">${Array.from(allSizes).join('-')}</span>`;
    infoTotalEl.innerHTML = '';
    const lbl = document.createTextNode('جمع کل: ');
    const val = document.createElement('span');
    val.className = 'price-blue';
    val.dataset.priceToman = String(look.total);
    val.textContent = formatPrice(look.total);
    infoTotalEl.appendChild(lbl);
    infoTotalEl.appendChild(val);
  }

  function swapInfo(look, dir) {
    const lines = [infoCollabEl, infoSeasonEl, infoCountEl, infoSizesEl, infoTotalEl];
    const outY = dir > 0 ? '-110%' : '110%';
    const inY = dir > 0 ? '110%' : '-110%';

    lines.forEach((el, i) => {
      el.animate([{ transform: 'translateY(0)' }, { transform: `translateY(${outY})` }], {
        duration: 420,
        delay: i * 55,
        easing: EXIT,
        fill: 'forwards',
      });
    });

    setTimeout(() => {
      renderInfoText(look);
      lines.forEach((el, i) => {
        el.animate([{ transform: `translateY(${inY})` }, { transform: 'translateY(0)' }], {
          duration: 760,
          delay: i * 55,
          easing: OUT,
          fill: 'forwards',
        });
      });
    }, 450);
  }

  function renderCollabMark(look) {
    const parts = look.collab.split('×').map((s) => s.trim());
    if (parts.length === 2) {
      collabMarkEl.innerHTML = `${parts[0].toUpperCase()}<br>×<br>${parts[1].toUpperCase()}`;
    } else {
      collabMarkEl.textContent = look.collab.toUpperCase();
    }
  }

  function swapCollabMark(look) {
    collabMarkEl.animate(
      [{ clipPath: 'inset(0 0 0 0)' }, { clipPath: 'inset(0 0 100% 0)' }],
      { duration: 450, easing: EXIT, fill: 'forwards' }
    );
    setTimeout(() => {
      renderCollabMark(look);
      collabMarkEl.animate(
        [{ clipPath: 'inset(100% 0 0 0)' }, { clipPath: 'inset(0 0 0 0)' }],
        { duration: 600, easing: OUT, fill: 'forwards' }
      );
    }, 460);
  }

  // ── Slide Transition ──
  function go(nextIdx, dir = 1) {
    const targetIdx = (nextIdx + LOOKS.length) % LOOKS.length;
    if (busy || targetIdx === currentIndex || !activeLayer) return;
    busy = true;
    closeMagnifier();

    const oldCtx = activeLayer;
    const newLook = LOOKS[targetIdx];
    const newCtx = createLayer(targetIdx);
    layersEl.appendChild(newCtx.layer);

    const newFrom = dir > 0 ? 'inset(0 0 0 100%)' : 'inset(0 100% 0 0)';
    const oldTo = dir > 0 ? 'inset(0 100% 0 0)' : 'inset(0 0 0 100%)';

    animateHotspotsOut(oldCtx);

    newCtx.layer.animate([{ clipPath: newFrom }, { clipPath: 'inset(0 0 0 0)' }], {
      duration: TRANSITION_MS,
      easing: EASE,
      fill: 'forwards',
    });
    oldCtx.layer.animate([{ clipPath: 'inset(0 0 0 0)' }, { clipPath: oldTo }], {
      duration: TRANSITION_MS,
      easing: EASE,
      fill: 'forwards',
    });

    newCtx.fig.animate(
      [
        {
          transform: `translateX(${dir * 16}vw) scale(1.06)`,
          filter: 'blur(6px)',
        },
        { transform: 'translateX(0) scale(1)', filter: 'blur(0px)' },
      ],
      { duration: TRANSITION_MS + 150, easing: EASE, fill: 'forwards' }
    );
    oldCtx.fig.animate(
      [
        { transform: 'translateX(0) scale(1)', filter: 'blur(0px)' },
        {
          transform: `translateX(${-dir * 22}vw) scale(.94)`,
          filter: 'blur(4px)',
        },
      ],
      { duration: TRANSITION_MS, easing: EASE, fill: 'forwards' }
    );

    const collabFirst = newLook.collab.split('×')[0].trim().toUpperCase();
    seamLabelEl.textContent = `${newLook.num} — ${collabFirst}`;
    const seamStartX = dir > 0 ? '100vw' : '0vw';
    const seamEndX = dir > 0 ? '0vw' : '100vw';
    seamEl.animate(
      [
        { transform: `translateX(${seamStartX})`, opacity: 1 },
        { transform: `translateX(${seamEndX})`, opacity: 1 },
      ],
      { duration: TRANSITION_MS, easing: EASE }
    );

    animateWordmarkOut(dir).then(() => {
      if (activeLayer === newCtx) {
        animateWordmarkIn(newLook.wordmark, dir, 28);
      }
    });

    updateCounter(targetIdx);
    swapInfo(newLook, dir);
    swapCollabMark(newLook);

    currentIndex = targetIdx;
    activeLayer = newCtx;
    refreshIndexActive();

    setTimeout(() => {
      animateHotspotsIn(newCtx, 0);
    }, TRANSITION_MS - 380);

    setTimeout(() => {
      oldCtx.layer.remove();
      newCtx.layer.getAnimations().forEach((a) => a.cancel());
      newCtx.fig.getAnimations().forEach((a) => a.cancel());
      newCtx.layer.style.clipPath = '';
      newCtx.fig.style.transform = '';
      newCtx.fig.style.filter = '';
      busy = false;
    }, TRANSITION_MS + 180);
  }

  // ── Variant Lookup ──
  function getItemSizes(item) {
    if (item && Array.isArray(item.sizes) && item.sizes.length) {
      return item.sizes.map((s) => String(s || '').trim()).filter(Boolean);
    }
    const seen = [];
    ((item && item.colors) || []).forEach((c) => {
      (c.variants || []).forEach((v) => {
        const sz = String(v.size || '').trim();
        if (sz && !seen.includes(sz)) seen.push(sz);
      });
    });
    return seen;
  }

  function findVariant(item, colorIdx, size) {
    if (!item || !Array.isArray(item.colors)) return null;
    const color = item.colors[colorIdx] || item.colors[0];
    if (!color || !Array.isArray(color.variants)) return null;
    const targetSize = String(size || '').trim().toUpperCase();
    if (!targetSize) {
      return color.variants[0] || null;
    }
    return (
      color.variants.find((v) => String(v.size || '').trim().toUpperCase() === targetSize) ||
      null
    );
  }

  function findVariantForSizeAcrossColors(item, size) {
    if (!item || !Array.isArray(item.colors)) return null;
    for (let cIdx = 0; cIdx < item.colors.length; cIdx++) {
      const v = findVariant(item, cIdx, size);
      if (v && v.stock > 0) {
        return { variant: v, colorIdx: cIdx };
      }
    }
    return null;
  }

  function findVariantColorName(item, variantId) {
    if (!item || !Array.isArray(item.colors)) return '';
    for (let cIdx = 0; cIdx < item.colors.length; cIdx++) {
      const c = item.colors[cIdx];
      if (c && Array.isArray(c.variants) && c.variants.some((v) => v.id === variantId)) {
        return String(c.name || '').trim();
      }
    }
    return '';
  }

  function findFirstInStockColorIdx(item) {
    if (!item || !Array.isArray(item.colors)) return 0;
    const idx = item.colors.findIndex(
      (c) => c && Array.isArray(c.variants) && c.variants.some((v) => v.stock > 0)
    );
    return idx >= 0 ? idx : 0;
  }

  function findBestInStockVariant(item, preferredSize = 'M') {
    if (!item || !Array.isArray(item.colors)) return null;
    const preferred = String(preferredSize || '').trim().toUpperCase();
    const firstColor = item.colors[0];
    if (firstColor && Array.isArray(firstColor.variants)) {
      const exactFirst =
        (preferred &&
          firstColor.variants.find(
            (v) => String(v.size || '').trim().toUpperCase() === preferred && v.stock > 0
          )) ||
        firstColor.variants.find((v) => v.stock > 0);
      if (exactFirst) return exactFirst;
    }
    for (let cIdx = 1; cIdx < item.colors.length; cIdx++) {
      const variants = (item.colors[cIdx] && item.colors[cIdx].variants) || [];
      const match =
        (preferred &&
          variants.find(
            (v) => String(v.size || '').trim().toUpperCase() === preferred && v.stock > 0
          )) ||
        variants.find((v) => v.stock > 0);
      if (match) return match;
    }
    return null;
  }

  // ── Cart API & Fly-to-Bag ──
  function flyToBag(sourceEl, imageUrl, item, isLookCrop = true) {
    if (!sourceEl || !bagBtn) return;
    const srcRect = sourceEl.getBoundingClientRect();
    const dstRect = bagBtn.getBoundingClientRect();

    const clone = document.createElement('div');
    clone.className = 'fly-clone crop-box';
    clone.style.left = `${srcRect.left + srcRect.width / 2 - 60}px`;
    clone.style.top = `${srcRect.top + srcRect.height / 2 - 75}px`;
    clone.appendChild(
      isLookCrop ? buildCropImg(imageUrl, item.x, item.y, item.z * 0.8) : buildFullImg(imageUrl)
    );
    document.body.appendChild(clone);

    const dx = dstRect.left + dstRect.width / 2 - (srcRect.left + srcRect.width / 2);
    const dy = dstRect.top + dstRect.height / 2 - (srcRect.top + srcRect.height / 2);

    const anim = clone.animate(
      [
        { transform: 'translate(0, 0) scale(1) rotate(0deg)', borderRadius: '3px' },
        {
          transform: `translate(${dx * 0.5}px, ${dy * 0.5 - 120}px) scale(0.7) rotate(-8deg)`,
          borderRadius: '6px',
          offset: 0.45,
        },
        {
          transform: `translate(${dx}px, ${dy}px) scale(0.08) rotate(0deg)`,
          borderRadius: '50%',
        },
      ],
      { duration: 950, easing: 'cubic-bezier(.5,0,.3,1)' }
    );

    anim.finished
      .then(() => {
        clone.remove();
        updateBagBadge(CART.total_quantity || 0);
      })
      .catch(() => clone.remove());
  }

  function updateBagBadge(newQty) {
    bagHeadEl.textContent = `سبد خرید (${toPersianDigits(newQty)})`;
    if (newQty === lastBagQty) {
      bagCountEl.textContent = toPersianDigits(newQty);
      return;
    }
    lastBagQty = newQty;
    bagBtn.classList.add('is-pulsing');
    setTimeout(() => bagBtn.classList.remove('is-pulsing'), 400);

    bagCountEl.animate(
      [{ transform: 'translateY(0)' }, { transform: 'translateY(-110%)' }],
      { duration: 280, easing: EXIT, fill: 'forwards' }
    ).finished.then(() => {
      bagCountEl.textContent = toPersianDigits(newQty);
      bagCountEl.animate(
        [{ transform: 'translateY(110%)' }, { transform: 'translateY(0)' }],
        { duration: 520, easing: OUT, fill: 'forwards' }
      );
    }).catch(() => {
      bagCountEl.textContent = toPersianDigits(newQty);
    });
  }

  async function addVariantToCart(
    variantId,
    quantity,
    sourceEl,
    imageUrl,
    item,
    sizeLabel,
    notify = true,
    isLookCrop = true
  ) {
    try {
      const res = await postJson(URLS.cartAdd, { variant_id: variantId, quantity });
      CART = res.cart;
      if (sourceEl && imageUrl && item) {
        flyToBag(sourceEl, imageUrl, item, isLookCrop);
      } else {
        updateBagBadge(CART.total_quantity || 0);
      }
      renderBagDrawer();
      if (notify) {
        const colorName = findVariantColorName(item, variantId);
        const showColor = colorName && colorName !== 'پیش‌فرض';
        const detailLabel = showColor ? `${colorName}، سایز ${sizeLabel}` : `سایز ${sizeLabel}`;
        showToast(`اضافه شد — ${item.name} (${detailLabel})`);
      }
      return true;
    } catch (err) {
      if (notify) {
        showToast(err.message || 'خطا در افزودن به سبد خرید');
      }
      return false;
    }
  }

  addLookBtn.addEventListener('click', async () => {
    const look = LOOKS[currentIndex];
    if (!look) return;
    let addedCount = 0;
    let skippedCount = 0;
    for (let i = 0; i < look.items.length; i++) {
      const item = look.items[i];
      const variant = findBestInStockVariant(item, 'M');
      if (!variant || variant.stock <= 0) {
        skippedCount++;
        continue;
      }
      const hsEl = activeLayer?.hotspots[i]?.tag || addLookBtn;
      const colorIdx = Math.max(
        0,
        (item.colors || []).findIndex((c) => (c.variants || []).some((v) => v.id === variant.id))
      );
      const visual = resolveItemVisual(item, colorIdx, variant, look.image_url);
      const ok = await addVariantToCart(
        variant.id,
        1,
        hsEl,
        visual.url,
        item,
        variant.size || '—',
        look.items.length === 1,
        visual.isLookCrop
      );
      if (ok) {
        addedCount++;
      } else {
        skippedCount++;
      }
      if (i < look.items.length - 1) {
        await new Promise((r) => setTimeout(r, 220));
      }
    }
    if (addedCount === 0) {
      showToast('متأسفانه اقلام این استایل در حال حاضر موجود نیست.');
    } else if (look.items.length > 1) {
      if (skippedCount > 0) {
        showToast(
          `${toPersianDigits(addedCount)} آیتم به سبد اضافه شد (${toPersianDigits(skippedCount)} آیتم ناموجود بود).`
        );
      } else {
        showToast(`${toPersianDigits(addedCount)} آیتم این استایل به سبد اضافه شد.`);
      }
    }
  });

  // ── Quick View Drawer ──
  function openQuickView(lookIdx, itemIdx) {
    closeAllPanels();
    const lookItem = LOOKS[lookIdx] && LOOKS[lookIdx].items && LOOKS[lookIdx].items[itemIdx];
    qvState = {
      lookIdx,
      itemIdx,
      colorIdx: findFirstInStockColorIdx(lookItem),
      size: null,
    };
    if (qvSizeGuideBoxEl) qvSizeGuideBoxEl.hidden = true;
    renderQuickView();
    scrimEl.classList.add('is-open');
    qvDrawerEl.classList.add('is-open');
    qvDrawerEl.setAttribute('aria-hidden', 'false');

    // Stagger reveal children
    const reveals = qvDrawerEl.querySelectorAll('.qv-reveal > *');
    reveals.forEach((el, idx) => {
      el.style.transitionDelay = `${idx * 45}ms`;
    });

    // Zoom entrance on close-up image (only for Lookbook cut-out crop)
    const item = LOOKS[lookIdx].items[itemIdx];
    if (!qvCloseupEl.classList.contains('is-product-photo')) {
      qvImgEl.animate(
        [
          { transform: `translate(${-item.x * 100}%, ${-item.y * 100}%) scale(1.25)` },
          { transform: `translate(${-item.x * 100}%, ${-item.y * 100}%) scale(1)` },
        ],
        { duration: 1400, easing: OUT }
      );
    }
  }

  function renderQuickView() {
    const look = LOOKS[qvState.lookIdx];
    const item = look.items[qvState.itemIdx];
    const color = item.colors[qvState.colorIdx] || item.colors[0] || { name: '', code: '#1d1d1d', variants: [] };
    const selectedVariantForImg = qvState.size ? findVariant(item, qvState.colorIdx, qvState.size) : null;
    const visual = resolveItemVisual(item, qvState.colorIdx, selectedVariantForImg, look.image_url);

    qvHeaderEl.innerHTML = `${look.collab_fa || look.collab} — <span class="ltr-iso" dir="ltr">${look.num}/${String(LOOKS.length).padStart(2, '0')}</span>`;
    if (visual.isLookCrop) {
      qvCloseupEl.classList.remove('is-product-photo');
      updateCropImg(qvImgEl, visual.url, item.x, item.y, item.z);
    } else {
      qvCloseupEl.classList.add('is-product-photo');
      qvImgEl.style.width = '';
      qvImgEl.style.transform = '';
      qvImgEl.src = visual.url;
    }

    qvCodeEl.textContent = `${item.code} · ${item.season || look.season}`;
    qvNameEl.textContent = item.name;
    qvPriceEl.dataset.priceToman = String(item.price);
    qvPriceEl.textContent = formatPrice(item.price);
    qvDescEl.textContent = item.description || '';
    qvColorNameEl.textContent = color.name;
    qvCompEl.textContent = item.composition || 'جزئیات متریال ثبت نشده است.';
    qvFitEl.textContent = item.fit_care || 'قواره استاندارد.';
    if (qvDetailLinkEl) {
      qvDetailLinkEl.href = item.detail_url || '/products/';
    }

    const guideOpen = Boolean(qvSizeGuideBoxEl && !qvSizeGuideBoxEl.hidden);
    qvSizeGuideLabelEl.textContent = guideOpen ? 'راهنمای سایز ▴' : 'راهنمای سایز ▾';
    qvSizeGuideLabelEl.classList.remove('is-error');
    if (qvSizeGuideBoxEl) {
      qvSizeGuideBoxEl.textContent =
        item.size_guide || 'جزئیات اندازه‌گیری این کالا در صفحه کامل محصول درج شده است.';
      qvSizeGuideLabelEl.setAttribute('aria-expanded', String(guideOpen));
    }

    // Swatches
    qvSwatchesEl.innerHTML = '';
    item.colors.forEach((c, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'swatch' + (idx === qvState.colorIdx ? ' is-active' : '');
      btn.style.background = c.code || '#1d1d1d';
      btn.setAttribute('aria-label', c.name);
      btn.addEventListener('click', () => {
        qvState.colorIdx = idx;
        qvState.size = null;
        qvCloseupEl.classList.add('is-flashing');
        setTimeout(() => qvCloseupEl.classList.remove('is-flashing'), 300);
        renderQuickView();
      });
      qvSwatchesEl.appendChild(btn);
    });

    // Sizes
    qvSizeGridEl.innerHTML = '';
    const qvSizes = getItemSizes(item);
    qvSizeGridEl.style.gridTemplateColumns = `repeat(${Math.min(Math.max(qvSizes.length, 1), 4)}, 1fr)`;
    qvSizes.forEach((sz) => {
      const variant = findVariant(item, qvState.colorIdx, sz);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'qv-size' + (qvState.size === sz ? ' is-active' : '');
      btn.textContent = sz;
      if (!variant || variant.stock <= 0) {
        btn.disabled = true;
      }
      btn.addEventListener('click', () => {
        if (!variant || variant.stock <= 0) return;
        qvState.size = sz;
        qvSizeGuideLabelEl.classList.remove('is-error');
        const guideOpen = Boolean(qvSizeGuideBoxEl && !qvSizeGuideBoxEl.hidden);
        qvSizeGuideLabelEl.textContent = guideOpen ? 'راهنمای سایز ▴' : 'راهنمای سایز ▾';
        renderQuickView();
      });
      qvSizeGridEl.appendChild(btn);
    });

    const selectedVariant = qvState.size ? findVariant(item, qvState.colorIdx, qvState.size) : null;
    const activePrice = selectedVariant ? selectedVariant.price : item.price;
    qvPriceEl.dataset.priceToman = String(activePrice);
    qvPriceEl.textContent = formatPrice(activePrice);
    qvAddBtn.classList.remove('is-added');
    qvAddTextEl.textContent = `افزودن به سبد … ${formatPrice(activePrice)}`;
  }

  if (qvSizeGuideLabelEl && qvSizeGuideBoxEl) {
    qvSizeGuideLabelEl.addEventListener('click', () => {
      const nextHidden = !qvSizeGuideBoxEl.hidden;
      qvSizeGuideBoxEl.hidden = nextHidden;
      qvSizeGuideLabelEl.classList.remove('is-error');
      qvSizeGuideLabelEl.setAttribute('aria-expanded', String(!nextHidden));
      qvSizeGuideLabelEl.textContent = nextHidden ? 'راهنمای سایز ▾' : 'راهنمای سایز ▴';
    });
  }

  qvAddBtn.addEventListener('click', async () => {
    const look = LOOKS[qvState.lookIdx];
    const item = look.items[qvState.itemIdx];
    if (!qvState.size) {
      qvSizeGridEl.classList.remove('is-shaking');
      void qvSizeGridEl.offsetWidth;
      qvSizeGridEl.classList.add('is-shaking');
      qvSizeGuideLabelEl.classList.add('is-error');
      qvSizeGuideLabelEl.textContent = 'لطفاً یک سایز انتخاب کنید';
      return;
    }

    const variant = findVariant(item, qvState.colorIdx, qvState.size);
    if (!variant) return;

    const visual = resolveItemVisual(item, qvState.colorIdx, variant, look.image_url);
    const ok = await addVariantToCart(
      variant.id,
      1,
      qvCloseupEl,
      visual.url,
      item,
      qvState.size,
      true,
      visual.isLookCrop
    );
    if (ok) {
      qvAddBtn.classList.add('is-added');
      qvAddTextEl.textContent = 'به سبد اضافه شد ✓';
      setTimeout(() => {
        qvAddBtn.classList.remove('is-added');
        qvAddTextEl.textContent = `افزودن به سبد … ${formatPrice(variant.price)}`;
      }, 1500);
    }
  });

  // ── Bag Drawer ──
  function renderBagDrawer(animateRows = false) {
    const qty = CART.total_quantity || 0;
    bagHeadEl.textContent = `سبد خرید (${toPersianDigits(qty)})`;
    bagCountEl.textContent = toPersianDigits(qty);

    bagSubtotalEl.dataset.priceToman = String(CART.subtotal || 0);
    bagSubtotalEl.textContent = formatPrice(CART.subtotal || 0);

    const ship = CART.shipping_cost || 0;
    bagShippingEl.dataset.priceToman = String(ship);
    bagShippingEl.textContent = ship === 0 ? 'رایگان' : formatPrice(ship);

    bagTotalEl.dataset.priceToman = String(CART.total || 0);
    bagTotalEl.textContent = formatPrice(CART.total || 0);

    bagCheckoutBtn.classList.toggle('is-disabled', !CART.items || CART.items.length === 0);

    if (!CART.items || CART.items.length === 0) {
      bagItemsEl.innerHTML =
        '<div class="bag-empty" dir="rtl">سبد خرید شما خالی است. روی تگ‌های لباس در استیج هاور کنید و سایز مورد نظر را انتخاب نمایید.</div>';
      return;
    }

    bagItemsEl.innerHTML = '';
    CART.items.forEach((row, idx) => {
      const el = document.createElement('div');
      el.className = 'bag-row';

      const thumb = document.createElement('div');
      thumb.className = 'crop-box bag-thumb';
      if (row.image_url) {
        const crop = row.crop || { x: 0.5, y: 0.5, z: 1.0, is_look: true };
        if (crop.is_look === false) {
          thumb.appendChild(buildFullImg(row.image_url));
        } else {
          thumb.appendChild(buildCropImg(row.image_url, crop.x, crop.y, crop.z * 0.8));
        }
      }

      const body = document.createElement('div');
      body.className = 'bag-row-body';

      const name = document.createElement('div');
      name.className = 'bag-row-name';
      name.dir = 'rtl';
      name.textContent = row.product_title;

      const meta = document.createElement('div');
      meta.className = 'bag-row-meta';
      const metaParts = [row.collab, row.color_name, row.size].filter(Boolean);
      meta.textContent = metaParts.join(' · ') || row.variant_name;

      const bottom = document.createElement('div');
      bottom.className = 'bag-row-bottom';

      const qtyBox = document.createElement('div');
      qtyBox.className = 'bag-qty';

      const minusBtn = document.createElement('button');
      minusBtn.type = 'button';
      minusBtn.className = 'qty-btn';
      minusBtn.textContent = '−';
      minusBtn.addEventListener('click', () => updateBagItem(row.item_id, row.quantity - 1, el));

      const qtyNum = document.createElement('span');
      qtyNum.textContent = toPersianDigits(row.quantity);

      const plusBtn = document.createElement('button');
      plusBtn.type = 'button';
      plusBtn.className = 'qty-btn';
      plusBtn.textContent = '+';
      plusBtn.addEventListener('click', () => updateBagItem(row.item_id, row.quantity + 1, el));

      qtyBox.appendChild(minusBtn);
      qtyBox.appendChild(qtyNum);
      qtyBox.appendChild(plusBtn);

      const price = document.createElement('span');
      price.className = 'bag-row-price';
      price.dir = 'rtl';
      price.dataset.priceToman = String(row.line_total);
      price.textContent = formatPrice(row.line_total);

      const removeBtn = document.createElement('button');
      removeBtn.type = 'button';
      removeBtn.className = 'bag-remove';
      removeBtn.textContent = 'حذف';
      removeBtn.addEventListener('click', () => removeBagItem(row.item_id, el));

      bottom.appendChild(qtyBox);
      bottom.appendChild(price);
      bottom.appendChild(removeBtn);

      body.appendChild(name);
      body.appendChild(meta);
      body.appendChild(bottom);

      el.appendChild(thumb);
      el.appendChild(body);
      bagItemsEl.appendChild(el);

      if (animateRows) {
        el.animate(
          [
            { transform: 'translateX(30px)', clipPath: 'inset(0 0 0 100%)' },
            { transform: 'translateX(0)', clipPath: 'inset(0 0 0 0)' },
          ],
          { duration: 600, delay: idx * 70, easing: OUT, fill: 'both' }
        );
      }
    });
  }

  async function updateBagItem(itemId, newQty, rowEl) {
    if (newQty <= 0) {
      return removeBagItem(itemId, rowEl);
    }
    try {
      const res = await postJson(`${URLS.cartUpdatePrefix}${itemId}/`, { quantity: newQty });
      CART = res.cart;
      updateBagBadge(CART.total_quantity || 0);
      renderBagDrawer();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function removeBagItem(itemId, rowEl) {
    if (rowEl) rowEl.classList.add('is-removing');
    try {
      const res = await postJson(`${URLS.cartRemovePrefix}${itemId}/`, {});
      setTimeout(() => {
        CART = res.cart;
        updateBagBadge(CART.total_quantity || 0);
        renderBagDrawer();
      }, 320);
    } catch (err) {
      if (rowEl) rowEl.classList.remove('is-removing');
      showToast(err.message);
    }
  }

  function openBagDrawer() {
    closeAllPanels();
    renderBagDrawer(true);
    scrimEl.classList.add('is-open');
    bagDrawerEl.classList.add('is-open');
    bagDrawerEl.setAttribute('aria-hidden', 'false');
  }

  // ── Search Overlay ──
  function renderSearch(queryText = '') {
    const q = queryText.trim().toLowerCase();
    const allPieces = [];
    LOOKS.forEach((look, lookIdx) => {
      look.items.forEach((item, itemIdx) => {
        allPieces.push({ look, lookIdx, item, itemIdx });
      });
    });

    const filtered = q
      ? allPieces.filter(({ look, item }) =>
          `${item.name} ${item.code} ${look.collab} ${look.collab_fa} ${item.category} ${item.description}`
            .toLowerCase()
            .includes(q)
        )
      : allPieces;

    searchCounterEl.textContent = q
      ? `${toPersianDigits(filtered.length)} محصول مطابق با «${q}»`
      : `${toPersianDigits(allPieces.length)} محصول در ${toPersianDigits(LOOKS.length)} استایل`;

    searchGridEl.innerHTML = '';
    filtered.forEach(({ look, lookIdx, item, itemIdx }, idx) => {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'search-card';
      card.dataset.cursor = 'مشاهده';

      const imgWrap = document.createElement('div');
      imgWrap.className = 'crop-box search-card-img';
      imgWrap.appendChild(buildCropImg(look.image_url, item.x, item.y, item.z * 0.9));

      const name = document.createElement('span');
      name.className = 'search-card-name';
      name.dir = 'rtl';
      name.textContent = item.name;

      const price = document.createElement('span');
      price.className = 'search-card-price';
      price.dir = 'rtl';
      price.dataset.priceToman = String(item.price);
      price.textContent = formatPrice(item.price);

      card.appendChild(imgWrap);
      card.appendChild(name);
      card.appendChild(price);

      card.addEventListener('click', () => {
        closeAllPanels();
        if (lookIdx !== currentIndex) {
          go(lookIdx, lookIdx > currentIndex ? 1 : -1);
          setTimeout(() => openQuickView(lookIdx, itemIdx), TRANSITION_MS + 120);
        } else {
          openQuickView(lookIdx, itemIdx);
        }
      });

      searchGridEl.appendChild(card);
      card.animate(
        [
          { transform: 'translateY(20px)', clipPath: 'inset(0 0 100% 0)' },
          { transform: 'translateY(0)', clipPath: 'inset(0 0 0 0)' },
        ],
        { duration: 600, delay: idx * 40, easing: OUT, fill: 'both' }
      );
    });
  }

  function openSearchOverlay() {
    closeAllPanels();
    scrimEl.classList.add('is-open');
    searchOverlayEl.classList.add('is-open');
    searchOverlayEl.setAttribute('aria-hidden', 'false');
    renderSearch(searchInputEl.value);
    setTimeout(() => searchInputEl.focus(), 180);
  }

  // ── Index Overlay ──
  function buildIndexGrid() {
    indexGridEl.innerHTML = '';
    LOOKS.forEach((look, idx) => {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'index-card' + (idx === currentIndex ? ' is-active' : '');
      card.dataset.cursor = 'مشاهده';

      const vis = document.createElement('div');
      vis.className = 'index-card-visual';

      const img = document.createElement('img');
      img.className = 'index-card-img';
      img.src = look.image_url;
      img.alt = look.collab;
      img.style.transitionDelay = `${idx * 70}ms`;
      vis.appendChild(img);

      const meta = document.createElement('div');
      meta.className = 'index-card-meta';
      const num = document.createElement('span');
      num.className = 'index-num';
      num.textContent = look.num;
      const right = document.createElement('div');
      const collab = document.createElement('div');
      collab.className = 'index-collab';
      collab.textContent = look.collab;
      const sub = document.createElement('div');
      sub.className = 'index-sub';
      sub.textContent = `${look.season} · ${toPersianDigits(look.items.length)} آیتم`;
      right.appendChild(collab);
      right.appendChild(sub);

      meta.appendChild(num);
      meta.appendChild(right);
      card.appendChild(vis);
      card.appendChild(meta);

      card.addEventListener('click', () => {
        closeAllPanels();
        if (idx !== currentIndex) {
          go(idx, idx > currentIndex ? 1 : -1);
        }
      });

      indexGridEl.appendChild(card);
    });
  }

  function refreshIndexActive() {
    indexGridEl.querySelectorAll('.index-card').forEach((card, idx) => {
      card.classList.toggle('is-active', idx === currentIndex);
    });
  }

  function openIndexOverlay() {
    closeAllPanels();
    refreshIndexActive();
    scrimEl.classList.add('is-open');
    indexOverlayEl.classList.add('is-open');
    indexOverlayEl.setAttribute('aria-hidden', 'false');
  }

  function closeAllPanels() {
    scrimEl.classList.remove('is-open');
    [qvDrawerEl, bagDrawerEl, searchOverlayEl, indexOverlayEl].forEach((panel) => {
      panel.classList.remove('is-open');
      panel.setAttribute('aria-hidden', 'true');
    });
    currWrapEl.classList.remove('is-open');
    currBtn.setAttribute('aria-expanded', 'false');
  }

  // ── Currency Switcher (Counting animation 900ms) ──
  function switchCurrency(nextCurr) {
    if (nextCurr === currentCurrency) return;
    const prevCurr = currentCurrency;
    currentCurrency = nextCurr;

    currWrapEl.querySelectorAll('.curr-opt').forEach((opt) => {
      opt.classList.toggle('is-active', opt.dataset.curr === nextCurr);
    });

    // Roll code label
    currCodeEl.animate(
      [{ transform: 'translateY(0)' }, { transform: 'translateY(-110%)' }],
      { duration: 220, easing: EXIT, fill: 'forwards' }
    ).finished.then(() => {
      currCodeEl.textContent = nextCurr;
      currCodeEl.animate(
        [{ transform: 'translateY(110%)' }, { transform: 'translateY(0)' }],
        { duration: 360, easing: OUT, fill: 'forwards' }
      );
    }).catch(() => {
      currCodeEl.textContent = nextCurr;
    });

    // Count all visible price nodes
    const priceEls = Array.from(document.querySelectorAll('[data-price-toman]'));
    const prevRate = CURRENCIES[prevCurr].rateFromToman;
    const nextRate = CURRENCIES[nextCurr].rateFromToman;
    const startTime = performance.now();
    const duration = 900;

    function tick(now) {
      const t = Math.min(1, (now - startTime) / duration);
      const easeOutQuart = 1 - Math.pow(1 - t, 4);
      priceEls.forEach((el) => {
        const toman = Number(el.dataset.priceToman) || 0;
        const fromVal = toman * prevRate;
        const toVal = toman * nextRate;
        const val = fromVal + (toVal - fromVal) * easeOutQuart;
        if (el.id === 'bagShipping' && toman === 0) {
          el.textContent = 'رایگان';
        } else {
          el.textContent = formatRawAmount(val, nextCurr);
        }
      });
      if (t < 1) {
        requestAnimationFrame(tick);
      }
    }
    requestAnimationFrame(tick);
  }

  // ── Hold-to-Zoom Magnifier ──
  let zoomTimer = null;
  let zoomActive = false;
  let zoomStart = { x: 0, y: 0 };
  let zoomCtx = null;

  function openMagnifier(x, y, ctx) {
    zoomActive = true;
    zoomCtx = ctx;
    zoomImgEl.src = LOOKS[ctx.lookIdx].image_url;
    zoomLensEl.classList.add('is-active');
    requestAnimationFrame(() => zoomLensEl.classList.add('is-open'));
    setCursorLabel('زوم');
    positionMagnifier(x, y);
  }

  function positionMagnifier(px, py) {
    if (!zoomActive || !zoomCtx || !zoomCtx.geom) return;
    zoomLensEl.style.transform = `translate3d(${px}px, ${py}px, 0)`;
    const g = zoomCtx.geom;
    const zoomScale = 2.4;
    const zw = g.imgW * zoomScale;
    const zh = g.imgH * zoomScale;
    const relX = (px - g.imgLeft) / g.imgW;
    const relY = (py - g.imgTop) / g.imgH;

    zoomImgEl.style.width = `${zw}px`;
    zoomImgEl.style.height = `${zh}px`;
    zoomImgEl.style.left = `${115 - relX * zw}px`;
    zoomImgEl.style.top = `${115 - relY * zh}px`;
  }

  function closeMagnifier() {
    if (zoomTimer) {
      clearTimeout(zoomTimer);
      zoomTimer = null;
    }
    if (!zoomActive) return;
    zoomActive = false;
    zoomLensEl.classList.remove('is-open');
    setTimeout(() => {
      if (!zoomActive) zoomLensEl.classList.remove('is-active');
    }, 280);
    setCursorLabel('');
  }

  function attachZoomListeners(hitEl, ctx) {
    hitEl.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || busy) return;
      zoomStart = { x: e.clientX, y: e.clientY };
      zoomTimer = setTimeout(() => {
        openMagnifier(e.clientX, e.clientY, ctx);
      }, 200);
    });
  }

  // ── Stage Drag & Wheel & Keyboard ──
  let dragStart = null;
  let dragging = false;

  stageEl.addEventListener('pointerdown', (e) => {
    if (busy || e.target.closest('.hotspot') || e.button !== 0) return;
    dragStart = { x: e.clientX, y: e.clientY };
    dragging = false;
  });

  window.addEventListener('pointermove', (e) => {
    if (zoomTimer && !zoomActive) {
      if (Math.hypot(e.clientX - zoomStart.x, e.clientY - zoomStart.y) > 6) {
        clearTimeout(zoomTimer);
        zoomTimer = null;
      }
    }
    if (zoomActive) {
      positionMagnifier(e.clientX, e.clientY);
      return;
    }

    if (!dragStart || busy) return;
    const dx = e.clientX - dragStart.x;
    if (!dragging && Math.abs(dx) > 6) {
      dragging = true;
    }
    if (dragging && activeLayer) {
      activeLayer.fig.style.transform = `translateX(${dx * 0.35}px) rotate(${dx * 0.004}deg)`;
      wordmarkEl.style.transform = `translate(calc(-50% + ${-dx * 0.08}px), -50%)`;
      setCursorLabel(dx < 0 ? 'بعدی ←' : '→ قبلی');
    }
  });

  window.addEventListener('pointerup', (e) => {
    closeMagnifier();
    if (!dragStart) return;
    const dx = e.clientX - dragStart.x;
    const wasDragging = dragging;
    dragStart = null;
    dragging = false;
    setCursorLabel('');

    if (!wasDragging || !activeLayer) return;

    if (Math.abs(dx) > 70) {
      activeLayer.fig.style.transform = '';
      go(currentIndex + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
    } else {
      activeLayer.fig.animate(
        [{ transform: activeLayer.fig.style.transform }, { transform: 'translateX(0) rotate(0deg)' }],
        { duration: 700, easing: OUT }
      );
      activeLayer.fig.style.transform = '';
    }
  });

  window.addEventListener(
    'wheel',
    (e) => {
      if (
        qvDrawerEl.classList.contains('is-open') ||
        bagDrawerEl.classList.contains('is-open') ||
        searchOverlayEl.classList.contains('is-open') ||
        indexOverlayEl.classList.contains('is-open')
      ) {
        return;
      }
      const now = Date.now();
      if (busy || now < wheelLockedUntil) return;
      const delta = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
      if (Math.abs(delta) > 18) {
        wheelLockedUntil = now + 1300;
        const dir = delta > 0 ? 1 : -1;
        go(currentIndex + dir, dir);
      }
    },
    { passive: true }
  );

  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeAllPanels();
      return;
    }
    if (document.activeElement === searchInputEl) return;
    if (e.key === 'ArrowRight') go(currentIndex + 1, 1);
    else if (e.key === 'ArrowLeft') go(currentIndex - 1, -1);
    else if (e.key.toLowerCase() === 'f') toggleFullscreen();
  });

  // ── Mouse Parallax ──
  const ptr = { tx: 0, ty: 0, sx: 0, sy: 0 };
  window.addEventListener('pointermove', (e) => {
    ptr.tx = e.clientX / window.innerWidth - 0.5;
    ptr.ty = e.clientY / window.innerHeight - 0.5;
  });

  function parallaxLoop() {
    ptr.sx += (ptr.tx - ptr.sx) * 0.06;
    ptr.sy += (ptr.ty - ptr.sy) * 0.06;
    if (activeLayer && !dragging) {
      activeLayer.figIn.style.transform = `translate3d(${ptr.sx * -18}px, ${ptr.sy * -10}px, 0) perspective(1400px) rotateY(${ptr.sx * 4}deg)`;
      wordmarkEl.style.transform = `translate(calc(-50% + ${ptr.sx * 46}px), calc(-50% + ${ptr.sy * 22}px))`;
    }
    requestAnimationFrame(parallaxLoop);
  }

  // ── Fullscreen Mode ──
  function toggleFullscreen() {
    document.body.classList.toggle('fs');
    const isFs = document.body.classList.contains('fs');
    fsLabelEl.textContent = isFs ? 'خروج از تمام‌صفحه' : 'تمام‌صفحه';
    fitWordmark();
  }

  // ── Custom Cursor ──
  let cursorOverrideLabel = '';
  function setCursorLabel(lbl) {
    cursorOverrideLabel = lbl || '';
    refreshCursorLabel();
  }

  let hoveredCursorTarget = null;
  function refreshCursorLabel() {
    const lbl =
      cursorOverrideLabel ||
      (hoveredCursorTarget ? hoveredCursorTarget.dataset.cursor || '' : '');
    if (lbl) {
      cursorLabelEl.textContent = lbl;
      cursorEl.classList.add('has-label');
    } else {
      cursorEl.classList.remove('has-label');
    }
  }

  if (window.matchMedia('(pointer: fine)').matches) {
    window.addEventListener('pointermove', (e) => {
      cursorEl.classList.add('is-visible');
      cursorEl.style.transform = `translate3d(${e.clientX}px, ${e.clientY}px, 0)`;
      const target = e.target.closest('button, a, [data-cursor]');
      hoveredCursorTarget = target;
      cursorEl.classList.toggle('is-hover', Boolean(e.target.closest('button, a')));
      refreshCursorLabel();
    });
    window.addEventListener('pointerdown', () => cursorEl.classList.add('is-down'));
    window.addEventListener('pointerup', () => cursorEl.classList.remove('is-down'));
    document.addEventListener('mouseleave', () => cursorEl.classList.remove('is-visible'));
  }

  // ── Button Bindings ──
  prevBtn.addEventListener('click', () => go(currentIndex - 1, -1));
  nextBtn.addEventListener('click', () => go(currentIndex + 1, 1));
  fsBtn.addEventListener('click', toggleFullscreen);
  bagBtn.addEventListener('click', openBagDrawer);
  bagCloseBtn.addEventListener('click', closeAllPanels);
  qvCloseBtn.addEventListener('click', closeAllPanels);
  searchBtn.addEventListener('click', openSearchOverlay);
  searchCloseBtn.addEventListener('click', closeAllPanels);
  searchInputEl.addEventListener('input', (e) => renderSearch(e.target.value));
  indexBtn.addEventListener('click', openIndexOverlay);
  indexCloseBtn.addEventListener('click', closeAllPanels);
  scrimEl.addEventListener('click', closeAllPanels);

  currBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const isOpen = currWrapEl.classList.toggle('is-open');
    currBtn.setAttribute('aria-expanded', String(isOpen));
  });

  currMenuEl.querySelectorAll('.curr-opt').forEach((opt) => {
    opt.addEventListener('click', () => {
      currWrapEl.classList.remove('is-open');
      currBtn.setAttribute('aria-expanded', 'false');
      switchCurrency(opt.dataset.curr);
    });
  });

  document.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'touch') {
      lastTouchTime = Date.now();
      if (!e.target.closest('.hotspot')) {
        const hadOpen = document.querySelector('.hotspot.is-open');
        document.querySelectorAll('.hotspot.is-open').forEach((openEl) => {
          openEl.classList.remove('is-open', 'is-touch-open');
        });
        if (hadOpen && activeLayer) layoutLayer(activeLayer);
      }
    } else if (e.pointerType === 'mouse') {
      lastTouchTime = 0;
    }
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('#currWrap')) {
      currWrapEl.classList.remove('is-open');
      currBtn.setAttribute('aria-expanded', 'false');
    }
  });

  window.addEventListener('resize', () => {
    fitWordmark();
    if (activeLayer) layoutLayer(activeLayer);
  });

  // ── Dots ──
  LOOKS.forEach((look, idx) => {
    const dot = document.createElement('button');
    dot.type = 'button';
    dot.className = 'dot-btn' + (idx === 0 ? ' is-active' : '');
    dot.dataset.cursor = toPersianDigits(look.num);
    dot.setAttribute('aria-label', `استایل ${look.num}`);
    dot.addEventListener('click', () => {
      if (idx !== currentIndex) go(idx, idx > currentIndex ? 1 : -1);
    });
    dotsEl.appendChild(dot);
  });

  // ── Preload & Intro ──
  function preloadRemainingImages() {
    LOOKS.slice(1).forEach((look) => {
      const im = new Image();
      im.src = look.image_url;
    });
  }

  function revealFirstLook() {
    const look0 = LOOKS[0];
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => {
        fitWordmark();
        if (activeLayer) layoutLayer(activeLayer);
      });
    }

    renderInfoText(look0);
    renderCollabMark(look0);
    updateCounter(0);

    activeLayer = createLayer(0);
    layersEl.appendChild(activeLayer.layer);
    layoutLayer(activeLayer);
    buildIndexGrid();
    renderBagDrawer();

    // Figure bottom-up clip & rise
    activeLayer.fig.animate(
      [
        {
          transform: 'translateY(14vh) scale(1.08)',
          clipPath: 'inset(100% 0 0 0)',
        },
        {
          transform: 'translateY(0) scale(1)',
          clipPath: 'inset(0 0 0 0)',
        },
      ],
      { duration: 950, easing: OUT, fill: 'both' }
    );

    animateWordmarkIn(look0.wordmark, 1, 30);

    const navEl = document.querySelector('.nav');
    document.querySelectorAll('.nav-item-in').forEach((el, idx) => {
      el.animate([{ transform: 'translateY(-120%)' }, { transform: 'translateY(0)' }], {
        duration: 500,
        delay: idx * 35,
        easing: OUT,
        fill: 'both',
      });
    });
    if (navEl) {
      setTimeout(() => navEl.classList.add('is-ready'), 780);
    }

    setTimeout(() => animateHotspotsIn(activeLayer, 0), 380);
    setTimeout(preloadRemainingImages, 450);
    requestAnimationFrame(parallaxLoop);
  }

  function finishLoaderImmediate() {
    if (!loaderEl) return;
    loaderEl.classList.add('is-done');
    loaderEl.style.display = 'none';
  }

  function runIntro() {
    if (REC_MODE) {
      finishLoaderImmediate();
      revealFirstLook();
      return;
    }

    // Reveal Look 01 immediately while fast curtain wipes cleanly over ~280ms
    revealFirstLook();

    const chars = Array.from(document.querySelectorAll('.loader-char > i'));
    chars.forEach((el, i) => {
      el.animate([{ transform: 'translateY(115%)' }, { transform: 'translateY(0)' }], {
        duration: 160,
        delay: i * 10,
        easing: OUT,
        fill: 'forwards',
      });
    });

    if (loaderCountEl) loaderCountEl.textContent = '100';

    setTimeout(() => {
      if (loaderEl) {
        loaderEl.classList.add('is-wiping');
      }
      setTimeout(finishLoaderImmediate, 320);
    }, 160);
  }

  runIntro();
})();
