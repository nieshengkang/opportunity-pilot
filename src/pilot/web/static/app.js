/* 商机智航 · 页面最小原生交互（无框架、无第三方依赖） */
(function () {
  "use strict";

  function clearInvalid(row) {
    row.querySelectorAll("[aria-invalid]").forEach(function (input) {
      input.removeAttribute("aria-invalid");
    });
  }

  function initSiteRows() {
    var containers = document.querySelectorAll("[data-site-rows]");
    containers.forEach(function (container) {
      var addButton = document.querySelector("[data-add-site]");
      if (addButton) {
        addButton.addEventListener("click", function () {
          var index = container.querySelectorAll(".site-row").length + 1;
          var row = document.createElement("div");
          row.className = "dynamic-row site-row";

          var input = document.createElement("input");
          input.name = "fields.site_readers";
          input.type = "text";
          input.inputMode = "numeric";
          input.placeholder = "园区 " + index + " 读头数";
          input.setAttribute("aria-label", "园区读头数量");

          var remove = document.createElement("button");
          remove.className = "btn btn-small btn-row-remove";
          remove.type = "button";
          remove.setAttribute("data-remove-row", "");
          remove.textContent = "移除";

          row.appendChild(input);
          row.appendChild(remove);
          container.appendChild(row);
          input.focus();
        });
      }
      container.addEventListener("click", function (event) {
        var button = event.target.closest("[data-remove-row]");
        if (!button) {
          return;
        }
        var row = button.closest(".site-row");
        if (!row) {
          return;
        }
        if (container.querySelectorAll(".site-row").length > 1) {
          row.remove();
        } else {
          clearInvalid(row);
          row.querySelectorAll("input").forEach(function (input) {
            input.value = "";
          });
        }
      });
    });
  }

  function nextSourceIndex(container) {
    var max = -1;
    container.querySelectorAll("input[name^='source_refs.']").forEach(function (input) {
      var match = /^source_refs\.(\d+)\./.exec(input.name);
      if (match) {
        max = Math.max(max, parseInt(match[1], 10));
      }
    });
    return max + 1;
  }

  function buildSourceRow(index) {
    var row = document.createElement("div");
    row.className = "dynamic-row source-row";
    row.setAttribute("data-source-row", "");
    row.setAttribute("data-index", String(index));

    var fields = [
      { suffix: "message_id", placeholder: "原话编号，例如 m-001", label: "原话编号" },
      { suffix: "field", placeholder: "字段名，例如 readers_total", label: "对应字段" },
      { suffix: "span", placeholder: "原文片段（可选）", label: "原文片段" }
    ];
    fields.forEach(function (item) {
      var input = document.createElement("input");
      input.name = "source_refs." + index + "." + item.suffix;
      input.type = "text";
      input.placeholder = item.placeholder;
      input.setAttribute("aria-label", item.label);
      row.appendChild(input);
    });

    var remove = document.createElement("button");
    remove.className = "btn btn-small btn-row-remove";
    remove.type = "button";
    remove.setAttribute("data-remove-row", "");
    remove.textContent = "移除";
    row.appendChild(remove);
    return row;
  }

  function initSourceRows() {
    var containers = document.querySelectorAll("[data-source-rows]");
    containers.forEach(function (container) {
      var addButton = document.querySelector("[data-add-source]");
      if (addButton) {
        addButton.addEventListener("click", function () {
          var row = buildSourceRow(nextSourceIndex(container));
          container.appendChild(row);
          var firstInput = row.querySelector("input");
          if (firstInput) {
            firstInput.focus();
          }
        });
      }
      container.addEventListener("click", function (event) {
        var button = event.target.closest("[data-remove-row]");
        if (!button) {
          return;
        }
        var row = button.closest(".source-row");
        if (row) {
          row.remove();
        }
      });
    });
  }

  function initSingleSubmit() {
    document.querySelectorAll("form[data-single-submit]").forEach(function (form) {
      form.addEventListener("submit", function () {
        window.setTimeout(function () {
          form.querySelectorAll("button[type='submit']").forEach(function (button) {
            button.disabled = true;
          });
        }, 0);
      });
    });
    window.addEventListener("pageshow", function () {
      document.querySelectorAll("form[data-single-submit] button[type='submit']").forEach(function (button) {
        button.disabled = false;
      });
    });
  }

  function init() {
    initSiteRows();
    initSourceRows();
    initSingleSubmit();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
