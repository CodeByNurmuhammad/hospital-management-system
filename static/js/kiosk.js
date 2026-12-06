/* Kiosk idle logout in the browser (decision 8, FR-01).
   The chip counts down from 2:00. The server restarts its idle clock only
   when a page is requested, so this count restarts only when a new page
   loads; at 0:00 the Logout form is sent and the login page opens. */
(function () {
  "use strict";
  var chip = document.querySelector("[data-kiosk-timeout]");
  var form = document.getElementById("logout-form");
  if (!chip || !form) {
    return;
  }
  var left = parseInt(chip.getAttribute("data-kiosk-timeout"), 10);
  var out = chip.querySelector("[data-kiosk-left]");

  function show() {
    var m = Math.floor(left / 60);
    var s = left % 60;
    out.textContent = m + ":" + (s < 10 ? "0" : "") + s;
  }

  show();
  var timer = setInterval(function () {
    left -= 1;
    if (left <= 0) {
      clearInterval(timer);
      form.submit();
    } else {
      show();
    }
  }, 1000);
})();
