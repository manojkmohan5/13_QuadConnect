/*
 * Five small things the pages share. None is needed to read or use a
 * page: without this script the menu still opens, nothing is hidden, a
 * search still runs and a form is still sent.
 */

/*
 * 1. "More" in the navigation is a <details>, so it opens and closes on its
 *    own summary. How it should behave depends on how it is laid out:
 *
 *    - On a small screen it is a menu that pops up over the page (the
 *      stylesheet positions it). A menu closes on Escape, with focus back
 *      on "More", and when the click or the focus goes somewhere else.
 *    - On a wide screen it opens in place, in the side navigation. There it
 *      stays as the reader left it, and starts open on one of its own pages.
 */
(function () {
  var more = document.querySelector("nav.site details");
  if (!more) { return; }
  var summary = more.querySelector("summary");
  var menu = more.querySelector(".menu");

  function popsUp() { return window.getComputedStyle(menu).position === "absolute"; }

  if (!popsUp() && summary.classList.contains("active")) { more.open = true; }

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && more.open && popsUp()) {
      more.open = false;
      summary.focus();
    }
  });
  document.addEventListener("click", function (event) {
    if (popsUp() && !more.contains(event.target)) { more.open = false; }
  });
  more.addEventListener("focusout", function (event) {
    if (popsUp() && event.relatedTarget && !more.contains(event.relatedTarget)) { more.open = false; }
  });
})();

/*
 * 2. The entrance: the main content of a page fades in and rises 12px, a
 *    few items one after another. One entrance per page, on load or when a
 *    block scrolls into view; nothing loops and nothing moves afterwards.
 *
 *    Drawn with Motion (motion.dev, the plain-JavaScript build of the
 *    Framer Motion library; static/vendor/motion/). What enters is marked
 *    in the templates: data-enter on an element, or data-enter-list on a
 *    list, whose first six items enter.
 *
 *    The stylesheet hides those elements only for people who have not asked
 *    for reduced motion, and shows them by itself after 1.2 s, so a page is
 *    never left blank if this script or Motion fails to load. A <noscript>
 *    rule in base.html shows them at once without JavaScript.
 */
(function () {
  var selector = "[data-enter], [data-enter-list] > :nth-child(-n+6)";
  var items = document.querySelectorAll(selector);
  if (!items.length || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }

  function show(elements) {
    Array.prototype.forEach.call(elements, function (element) {
      element.style.opacity = 1;
      element.style.animation = "none";
    });
  }
  // No Motion, or this script ran so late that the stylesheet has already
  // shown everything: leave the page as it is.
  if (!window.Motion || performance.now() > 1000) { show(items); return; }
  // From here this script brings each one in as it comes into view, so the
  // stylesheet's safety net is stood down: otherwise what is further down
  // the page would show at 1.2 s, then blink out and in when scrolled to.
  Array.prototype.forEach.call(items, function (element) { element.style.animation = "none"; });

  // Elements that come into view together enter together, 50 ms apart.
  var batch = [];
  function flush() {
    var elements = batch;
    batch = [];
    window.Motion.animate(elements, { opacity: [0, 1], y: [12, 0] }, {
      duration: 0.45,
      ease: [0.22, 1, 0.36, 1],
      delay: function (index) { return Math.min(index, 6) * 0.05; }
    });
  }
  window.Motion.inView(selector, function (element) {
    if (!batch.length) { window.requestAnimationFrame(flush); }
    batch.push(element);
  });
})();

/*
 * 3. "Ask in plain English": a search waits for the language model, about
 *    ten seconds on a laptop's processor. While it does, the line beside
 *    Search says so and counts the seconds, and Search is disabled: a second
 *    click would start a second search, which waits for the first and then
 *    gets the keyword parser. Without this script, the browser's own loading
 *    indicator is all there is.
 */
(function () {
  var status = document.querySelector("[data-reading]");
  if (!status) { return; }
  var form = status.closest("form");
  var button = form.querySelector("button[type=submit]");
  var timer = null;

  function reading() {
    var started = Date.now();
    // The words are announced once; the counting seconds are for the eyes only.
    status.innerHTML = '<span class="spinner" aria-hidden="true"></span>' +
      "The language model is reading your request…" +
      ' <span class="seconds" aria-hidden="true">0 s</span>';
    var seconds = status.querySelector(".seconds");
    timer = window.setInterval(function () {
      seconds.textContent = Math.round((Date.now() - started) / 1000) + " s";
    }, 1000);
    button.disabled = true;
    form.setAttribute("aria-busy", "true");
  }

  form.addEventListener("submit", function () {
    // Too short to search: the server answers at once with how to fix it.
    if (form.elements.q.value.trim().length >= 3) { reading(); }
  });
  Array.prototype.forEach.call(document.querySelectorAll(".samples a"), function (link) {
    link.addEventListener("click", function (event) {
      if (!(event.ctrlKey || event.metaKey || event.shiftKey)) { reading(); }  // not when it opens a new tab
    });
  });
  // Back on this page from the results, the browser may restore it as it was left.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) { return; }
    window.clearInterval(timer);
    status.textContent = "";
    button.disabled = false;
    form.removeAttribute("aria-busy");
  });
})();

/*
 * 4. A form that saves something is sent once. A double click on "Create
 *    account" sent it twice: the first copy made the account, and the
 *    second found its username taken. So once a POST form is on its way,
 *    its buttons are disabled (the server still answers a second copy
 *    properly, for when this script does not run). Back on the page, the
 *    browser may restore it as it was left, so they are enabled again.
 */
(function () {
  function busy(form, on) {
    Array.prototype.forEach.call(form.querySelectorAll("button"), function (button) {
      button.disabled = on;
    });
    if (on) { form.setAttribute("aria-busy", "true"); } else { form.removeAttribute("aria-busy"); }
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.method !== "post" || event.defaultPrevented) { return; }
    // After the browser has read the form, so a named button still sends its value.
    window.setTimeout(function () { busy(form, true); }, 0);
  });
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) { return; }
    Array.prototype.forEach.call(document.querySelectorAll('form[method="post"][aria-busy]'), function (form) {
      busy(form, false);
    });
  });
})();

/*
 * 5. The landing page's example pass. As it comes in, the Squad Connect
 *    pass behind it fans out, the stamp of the place lands, and the two
 *    notes pop up, one after the other; all of it is over in under two
 *    seconds and never repeats. The pass leans a little toward the mouse.
 *    Only for people who have not asked for reduced motion.
 */
(function () {
  if (!window.Motion || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }
  var animate = window.Motion.animate;

  var stage = document.querySelector("[data-pass]");
  // Late, the stylesheet has already shown the pass: leave it be (see 2).
  if (stage && performance.now() < 1000) {
    var back = stage.querySelector(".pass-back");
    var pops = stage.querySelectorAll(".stamp, .note-bubble");
    back.style.transform = "rotate(-7deg)";
    Array.prototype.forEach.call(pops, function (element) { element.style.opacity = 0; });
    animate(back, { rotate: [-7, 0] }, { type: "spring", stiffness: 140, damping: 14, delay: 0.25 });
    animate(stage.querySelector(".stamp"), { opacity: [0, 1], scale: [1.6, 1] },
      { type: "spring", stiffness: 260, damping: 16, delay: 0.45 });
    animate(stage.querySelectorAll(".note-bubble"), { opacity: [0, 1], y: [12, 0], scale: [0.85, 1] },
      { type: "spring", stiffness: 300, damping: 18, delay: window.Motion.stagger(0.3, { startDelay: 0.75 }) });
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-tilt]"), function (card) {
    card.addEventListener("pointermove", function (event) {
      if (event.pointerType !== "mouse") { return; }
      var box = card.getBoundingClientRect();
      card.style.setProperty("--ry", ((event.clientX - box.left) / box.width - 0.5) * 8 + "deg");
      card.style.setProperty("--rx", ((event.clientY - box.top) / box.height - 0.5) * -8 + "deg");
    });
    card.addEventListener("pointerleave", function () {
      card.style.removeProperty("--rx");
      card.style.removeProperty("--ry");
    });
  });
})();
