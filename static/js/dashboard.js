/* Dashboard shell behaviour: sidebar toggle and profile menu. */

(function () {
  "use strict";

  document.querySelectorAll("table").forEach(function (table) {
    if (!table.parentElement.classList.contains("table-scroll")) {
      var wrapper = document.createElement("div");
      wrapper.className = "table-scroll";
      table.parentNode.insertBefore(wrapper, table);
      wrapper.appendChild(table);
    }
  });

  var toggle = document.querySelector("[data-sidebar-toggle]");
  var sidebar = document.querySelector("[data-sidebar]");

  if (toggle && sidebar) {
    toggle.addEventListener("click", function () {
      sidebar.classList.toggle("is-open");
      toggle.setAttribute(
        "aria-expanded",
        sidebar.classList.contains("is-open") ? "true" : "false"
      );
    });
  }

  var menuButton = document.querySelector("[data-menu-button]");
  var menu = document.querySelector("[data-menu]");

  if (menuButton && menu) {
    menuButton.addEventListener("click", function (event) {
      event.stopPropagation();
      menu.classList.toggle("is-open");
      menuButton.setAttribute(
        "aria-expanded",
        menu.classList.contains("is-open") ? "true" : "false"
      );
    });

    document.addEventListener("click", function () {
      menu.classList.remove("is-open");
      menuButton.setAttribute("aria-expanded", "false");
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        menu.classList.remove("is-open");
      }
    });
  }
})();
