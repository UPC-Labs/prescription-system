/* DiaRx: small enhancements. Every page still works without JavaScript. */
(function () {
  "use strict";

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // textContent, never innerHTML
    return node;
  }

  // Success messages fade out on their own.
  document.querySelectorAll(".notice[data-autohide]").forEach(function (notice) {
    setTimeout(function () { notice.remove(); }, 6000);
  });

  // Patient list: filter rows while typing. Pressing Enter still searches on the server.
  var filter = document.getElementById("table-filter");
  var rows = Array.prototype.slice.call(document.querySelectorAll("[data-filter-row]"));
  if (filter && rows.length) {
    var empty = document.getElementById("filter-empty");
    filter.addEventListener("input", function () {
      var query = filter.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var match = !query || row.textContent.toLowerCase().indexOf(query) !== -1;
        row.hidden = !match;
        if (match) shown += 1;
      });
      if (empty) empty.hidden = shown !== 0;
    });
  }

  // Patient form: live BMI.
  var weight = document.getElementById("f-weight_kg");
  var height = document.getElementById("f-height_cm");
  var bmiLine = document.getElementById("bmi-line");
  if (weight && height && bmiLine) {
    var showBmi = function () {
      var w = parseFloat(weight.value);
      var h = parseFloat(height.value);
      if (w > 0 && h > 0) {
        bmiLine.textContent = "BMI " + (w / Math.pow(h / 100, 2)).toFixed(1) + " kg/m² (calculated)";
      } else {
        bmiLine.textContent = "";
      }
    };
    weight.addEventListener("input", showBmi);
    height.addEventListener("input", showBmi);
    showBmi();
  }

  // Name matcher: ask the server what a typed medicine name could be.
  var CONFIDENCE = {
    exact: { cls: "good", text: "Exact match" },
    close: { cls: "minor", text: "Close match, confirm" },
    check: { cls: "moderate", text: "Weak match, check" }
  };

  document.querySelectorAll("[data-matcher]").forEach(function (box) {
    var input = box.querySelector("input");
    var list = box.querySelector(".matches");
    var endpoint = box.getAttribute("data-endpoint");
    var timer = null;
    var latest = 0;

    function render(items) {
      list.textContent = "";
      if (!items.length) {
        list.appendChild(el("li", "no-match", "No close match. Check the spelling, or search the drug library below."));
        return;
      }
      items.forEach(function (m) {
        var li = el("li");
        var top = el("div", "match-top");
        top.appendChild(el("strong", "match-name", m.name));
        top.appendChild(el("span", "match-kind", m.kind === "brand" ? "brand name" : "generic name"));
        var level = CONFIDENCE[m.confidence] || CONFIDENCE.check;
        var chip = el("span", "caps caps--" + level.cls, level.text + (m.exact ? "" : " (" + m.score + ")"));
        top.appendChild(chip);
        li.appendChild(top);
        var parts = m.ingredients.map(function (i) { return i.generic_name + " (" + i.drug_class + ")"; });
        li.appendChild(el("p", "match-ingredients", "Contains " + parts.join(" + ")));
        list.appendChild(li);
      });
    }

    function search() {
      var text = input.value.trim();
      if (!text) { list.textContent = ""; return; }
      var ticket = ++latest;
      fetch(endpoint + "?q=" + encodeURIComponent(text), { headers: { Accept: "application/json" } })
        .then(function (r) {
          if (!r.ok) throw new Error("bad status");
          return r.json();
        })
        .then(function (items) { if (ticket === latest) render(items); })
        .catch(function () {
          if (ticket !== latest) return;
          list.textContent = "";
          list.appendChild(el("li", "no-match", "The matcher could not be reached. Reload the page and sign in again if needed."));
        });
    }

    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(search, 200);
    });
  });

  // Confirm before a destructive form is sent.
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) event.preventDefault();
    });
  });

  // Reading a prescription can take a while: show that something is happening.
  document.querySelectorAll("form[data-busy-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type=submit]");
      if (!button || !form.checkValidity()) return;
      setTimeout(function () {
        button.disabled = true;
        button.textContent = button.getAttribute("data-busy-text") || "Working";
      }, 0);
    });
  });
})();
