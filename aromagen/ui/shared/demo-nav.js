(function () {
  var MODES = [
    { id: 'study', label: 'Multimodal', href: '/demo/' },
    { id: 'simplex', label: 'Simplex navigation', href: '/simplex/' },
    { id: 'kv', label: 'KV facilitator', href: '/ramp_demo/' },
    { id: 'kv_participant', label: 'KV participant', href: '/ramp_demo/participant.html' },
  ];

  var path = window.location.pathname || '';
  var active = 'study';
  if (path.indexOf('/simplex') !== -1) active = 'simplex';
  else if (path.indexOf('/ramp_demo/participant') !== -1) active = 'kv_participant';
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