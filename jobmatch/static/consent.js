// Register stays off until the data notice was scrolled to the end and the box is ticked.
(function () {
  var box = document.getElementById("notice"), agree = document.getElementById("agree"),
      button = document.getElementById("submit"), hint = document.getElementById("hint");
  if (!box) return;
  function check() {
    if (box.scrollTop + box.clientHeight >= box.scrollHeight - 8) { agree.disabled = false; hint.hidden = true; }
    button.disabled = !agree.checked;
  }
  box.addEventListener("scroll", check);
  agree.addEventListener("change", check);
  check();
})();
