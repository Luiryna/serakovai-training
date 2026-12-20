// Мелкие удобства сайта. Без этого файла всё работает: шаги отмечаются обычной отправкой формы.
(function () {
  "use strict";

  function csrfToken(form) {
    var input = form.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }

  // Отметка шага без перезагрузки страницы.
  document.querySelectorAll("form.step-form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var button = form.querySelector("button.step-check");
      if (!button || !window.fetch) { return; }
      event.preventDefault();
      button.disabled = true;
      fetch(form.action, {
        method: "POST",
        headers: {"X-CSRFToken": csrfToken(form), "X-Requested-With": "fetch"},
        credentials: "same-origin"
      }).then(function (response) {
        return response.json().then(function (data) { return {ok: response.ok, data: data}; });
      }).then(function (answer) {
        if (answer.ok) {
          button.setAttribute("aria-pressed", answer.data.checked ? "true" : "false");
          form.closest("li").classList.toggle("step-done", answer.data.checked);
        } else {
          window.location.reload();
        }
      }).catch(function () {
        form.submit();
      }).finally(function () {
        button.disabled = false;
      });
    });
  });

  // На узком экране строка разделов листается: открытый раздел должен быть виден сразу.
  var tabs = document.querySelector(".tabs");
  var currentTab = tabs && tabs.querySelector('[aria-current="page"]');
  if (currentTab && tabs.scrollWidth > tabs.clientWidth) {
    tabs.scrollLeft = currentTab.offsetLeft - tabs.offsetLeft - (tabs.clientWidth - currentTab.offsetWidth) / 2;
  }

  // Кнопка «Скопировать» у команд.
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var text = button.getAttribute("data-copy");
      if (!navigator.clipboard) { return; }
      navigator.clipboard.writeText(text).then(function () {
        var old = button.textContent;
        button.textContent = "Скопировано";
        setTimeout(function () { button.textContent = old; }, 1500);
      });
    });
  });
})();
