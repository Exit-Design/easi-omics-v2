(() => {
  const root = document.documentElement;
  const toggle = document.querySelector('.hd-btn');
  const menu = document.getElementById('menu');
  const phone = matchMedia('(max-width: 1199px)');
  const layout = () => root.classList.toggle('flow', phone.matches);
  layout();
  phone.addEventListener('change', layout);
  root.dataset.foot = document.querySelector('.footer-links') ? 'links' : 'cards';
  function show(open) {
    root.classList.toggle('menu-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    menu.setAttribute('aria-hidden', String(!open));
    document.querySelectorAll('main,footer,.hd-logo').forEach(el => el.inert = open);
    if (open) {
      menu.querySelector('a[href]')?.focus({preventScroll: true});
    } else {
      toggle.focus({preventScroll: true});
    }
  }
  toggle.addEventListener('click', () => show(!root.classList.contains('menu-open')));
  document.addEventListener('keydown', e => {
    if (!root.classList.contains('menu-open')) return;
    if (e.key === 'Escape') show(false);
    if (e.key !== 'Tab') return;
    const links = [...menu.querySelectorAll('a[href]')].filter(a => a.getClientRects().length);
    const last = links[links.length - 1];
    if (e.shiftKey && document.activeElement === toggle && last) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      toggle.focus();
    }
  });
  window.addEventListener('pageshow', e => { if (e.persisted) show(false); });
})();
