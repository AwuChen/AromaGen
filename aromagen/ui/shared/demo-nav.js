(function () {
  var MODES = [
    { id: 'study', label: 'Multimodal', href: '/demo/' },
    { id: 'simplex', label: 'Simplex navigation', href: '/simplex/' },
    { id: 'kv', label: 'KV-cache pilot', href: '/ramp_demo/' },
  ];

  var path = window.location.pathname || '';
  var active = 'study';
  if (path.indexOf('/simplex') !== -1) active = 'simplex';
  else if (path.indexOf('/ramp_demo') !== -1) active = 'kv';

  var nav = document.createElement('nav');
  nav.className = 'demo-shell-nav';
  nav.setAttribute('aria-label', 'Demo modes');

  MODES.forEach(function (mode) {
    var link = document.createElement('a');
    link.href = mode.href;
    link.textContent = mode.label;
    link.className = 'demo-shell-tab' + (mode.id === active ? ' is-active' : '');
    if (mode.id === active) {
      link.setAttribute('aria-current', 'page');
    }
    nav.appendChild(link);
  });

  document.body.insertBefore(nav, document.body.firstChild);
})();