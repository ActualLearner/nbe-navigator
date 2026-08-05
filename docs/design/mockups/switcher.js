/* Shared palette/mode switcher for all mockup pages */
(function () {
  var html = document.documentElement;
  var PALS = [
    { id: "teal",   name: "Stone & Teal",  swatch: "#147D74" },
    { id: "copper", name: "Ledger Copper", swatch: "#B0562B" },
    { id: "forest", name: "Forest Birr",   swatch: "#1E6B4F" },
    { id: "cobalt", name: "Cobalt & Amber",swatch: "#1F4BAB" }
  ];
  var pal  = localStorage.getItem("mock-palette") || "teal";
  var mode = localStorage.getItem("mock-mode") || "light";
  html.setAttribute("data-palette", pal);
  html.setAttribute("data-mode", mode);

  document.addEventListener("DOMContentLoaded", function () {
    var box = document.createElement("div");
    box.id = "switcher";
    box.innerHTML =
      '<div class="sw-title">Palette</div><div class="sw-row"></div>' +
      '<button class="sw-mode"></button>' +
      '<a class="sw-back" href="index.html">&larr; all mockups</a>';
    var row = box.querySelector(".sw-row");
    PALS.forEach(function (p) {
      var b = document.createElement("button");
      b.className = "sw-pal" + (p.id === pal ? " on" : "");
      b.title = p.name;
      b.innerHTML = '<i style="background:' + p.swatch + '"></i>';
      b.onclick = function () {
        pal = p.id;
        localStorage.setItem("mock-palette", pal);
        html.setAttribute("data-palette", pal);
        box.querySelectorAll(".sw-pal").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
      };
      row.appendChild(b);
    });
    var mb = box.querySelector(".sw-mode");
    function lbl() { mb.textContent = mode === "light" ? "☾  Dark mode" : "☀  Light mode"; }
    lbl();
    mb.onclick = function () {
      mode = mode === "light" ? "dark" : "light";
      localStorage.setItem("mock-mode", mode);
      html.setAttribute("data-mode", mode);
      lbl();
    };
    document.body.appendChild(box);
  });
})();
