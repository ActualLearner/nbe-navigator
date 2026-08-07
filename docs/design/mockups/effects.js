/* Shared v2 effects: scramble stats, count-up, guilloché, scroll reveal, autotype demo */
document.documentElement.classList.add("js");

(function () {
  var reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- Guilloché rosette generator (24 rotated ellipses) ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("svg[data-guilloche]").forEach(function (svg) {
      var g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.setAttribute("fill", "none");
      g.setAttribute("stroke", "currentColor");
      g.setAttribute("stroke-width", ".6");
      for (var i = 0; i < 24; i++) {
        var e = document.createElementNS("http://www.w3.org/2000/svg", "ellipse");
        e.setAttribute("cx", "300"); e.setAttribute("cy", "300");
        e.setAttribute("rx", "280"); e.setAttribute("ry", "105");
        e.setAttribute("transform", "rotate(" + i * 7.5 + " 300 300)");
        g.appendChild(e);
      }
      svg.appendChild(g);
    });

    /* ---------- Scramble-settle + count-up stats ---------- */
    function scramble(el) {
      var final = el.dataset.value;
      if (reduced) { el.textContent = final; return; }
      var duration = 1100, frameMs = 1000 / 30, t0 = performance.now(), last = 0;
      function tick(now) {
        if (now - last >= frameMs) {
          last = now;
          var t = Math.min((now - t0) / duration, 1);
          var settled = Math.floor(t * final.length);
          el.textContent = final.split("").map(function (ch, i) {
            if (i < settled || !/[0-9]/.test(ch)) return ch;
            return String((Math.random() * 10) | 0);
          }).join("");
          if (t >= 1) { el.textContent = final; return; }
        }
        requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    }
    function countUp(el) {
      var target = parseInt(el.dataset.countup, 10);
      if (reduced) { el.textContent = target.toLocaleString("en"); return; }
      var duration = 1300, t0 = performance.now();
      function ease(t) { return 1 - Math.pow(2, -10 * t); }
      (function tick(now) {
        var t = Math.min((now - t0) / duration, 1);
        el.textContent = Math.round(target * ease(t)).toLocaleString("en");
        if (t < 1) requestAnimationFrame(tick);
      })(performance.now());
    }
    var statIO = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target;
        statIO.unobserve(el);
        var delay = (parseInt(el.dataset.stagger || "0", 10)) * 120;
        setTimeout(function () {
          if (el.dataset.value !== undefined) scramble(el);
          else countUp(el);
        }, delay);
      });
    }, { threshold: 0.4 });
    document.querySelectorAll(".stat-num[data-value], [data-countup]").forEach(function (el) {
      el.setAttribute("aria-label", el.dataset.value || el.dataset.countup);
      statIO.observe(el);
    });

    /* ---------- Scroll reveal ---------- */
    var revIO = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("is-visible"); revIO.unobserve(e.target); }
      });
    }, { threshold: 0.15, rootMargin: "0px 0px -40px 0px" });
    document.querySelectorAll(".reveal").forEach(function (el) { revIO.observe(el); });

    /* ---------- Autotyping chat demo ---------- */
    var demoQ = document.getElementById("demo-q");
    if (demoQ) {
      var answers = Array.prototype.slice.call(document.querySelectorAll(".demo-answer"));
      var scripts = answers.map(function (a) { return a.dataset.question; });
      var idx = 0, running = false, visible = false;
      var thinking = document.getElementById("demo-thinking");

      function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
      async function typeText(el, text) {
        el.textContent = "";
        for (var i = 0; i < text.length; i++) {
          el.textContent += text[i];
          await sleep(28 + Math.random() * 40);
        }
      }
      async function loop() {
        if (running) return; running = true;
        while (true) {
          if (!visible) { await sleep(600); continue; }
          answers.forEach(function (a) { a.classList.remove("shown"); });
          if (reduced) {
            demoQ.textContent = scripts[idx];
            answers[idx].classList.add("shown");
            await sleep(6000);
          } else {
            await typeText(demoQ, scripts[idx]);
            thinking.classList.add("on");
            await sleep(900);
            thinking.classList.remove("on");
            answers[idx].classList.add("shown");
            await sleep(6500);
          }
          idx = (idx + 1) % answers.length;
        }
      }
      new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { visible = e.isIntersecting; });
        loop();
      }, { threshold: 0.3 }).observe(demoQ.closest(".demo-frame"));
    }

    /* ---------- "/" focuses search where present ---------- */
    var slashTarget = document.querySelector("[data-slash-focus]");
    if (slashTarget) {
      document.addEventListener("keydown", function (e) {
        if (e.key === "/" && !/INPUT|TEXTAREA/.test(document.activeElement.tagName) && !e.metaKey && !e.ctrlKey) {
          e.preventDefault(); slashTarget.focus();
        }
      });
    }
  });
})();
