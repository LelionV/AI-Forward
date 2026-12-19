// Small progressive enhancements; every page works without JavaScript.
(function () {
  "use strict";

  // Mobile navigation (public site and portal sidebar)
  document.querySelectorAll("[data-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = document.querySelector(btn.getAttribute("data-toggle"));
      if (target) {
        var open = target.classList.toggle("open");
        btn.setAttribute("aria-expanded", open ? "true" : "false");
      }
    });
  });

  // Dismissible alerts
  document.querySelectorAll(".alert .close").forEach(function (btn) {
    btn.addEventListener("click", function () { btn.closest(".alert").remove(); });
  });

  // Close <details> menus when clicking elsewhere
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.user-menu[open], details.menu-pop[open]").forEach(function (d) {
      if (!d.contains(e.target)) d.removeAttribute("open");
    });
  });

  // Confirm destructive actions
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (e) {
      if (!window.confirm(el.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Bulk selection on management tables
  var master = document.querySelector("[data-select-all]");
  if (master) {
    var boxes = document.querySelectorAll("input[name=ids]");
    var counter = document.querySelector("[data-selected-count]");
    var update = function () {
      var n = Array.prototype.filter.call(boxes, function (b) { return b.checked; }).length;
      if (counter) counter.textContent = n;
    };
    master.addEventListener("change", function () {
      boxes.forEach(function (b) { b.checked = master.checked; });
      update();
    });
    boxes.forEach(function (b) { b.addEventListener("change", update); });
  }

  // Unit formset: add a new blank unit form, and grey out units marked for deletion
  var addBtn = document.querySelector("[data-add-unit]");
  if (addBtn) {
    var total = document.getElementById("id_units-TOTAL_FORMS");
    var template = document.getElementById("unit-empty-form");
    var list = document.getElementById("unit-forms");
    addBtn.addEventListener("click", function () {
      var index = parseInt(total.value, 10);
      var html = template.innerHTML.replace(/__prefix__/g, index);
      var wrap = document.createElement("div");
      wrap.innerHTML = html.trim();
      var node = wrap.firstChild;
      var orderInput = node.querySelector("input[name$='-order']");
      if (orderInput) orderInput.value = index + 1;
      list.appendChild(node);
      total.value = index + 1;
      node.querySelector("input[name$='-title']").focus();
    });
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches(".formset-unit input[name$='-DELETE']")) {
      e.target.closest(".formset-unit").classList.toggle("marked-delete", e.target.checked);
    }
  });
})();
