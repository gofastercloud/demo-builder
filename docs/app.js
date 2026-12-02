// demo-builder interactive showcase — Header scroll state, runtime install switcher,
// demo video/fallback toggle, accessible tab groups, scroll reveals, and copy buttons.

const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ── 1. Header Scroll Separation ────────────────────────────────────────── */
const siteHeader = document.getElementById('site-header');
function syncHeaderScroll() {
  if (!siteHeader) return;
  siteHeader.classList.toggle('scrolled', window.scrollY > 16);
}
window.addEventListener('scroll', syncHeaderScroll, { passive: true });
syncHeaderScroll();

/* ── 2. Hero Runtime Install Switcher ───────────────────────────────────── */
const RUNTIME_COMMANDS = {
  claude: {
    cmd: 'claude plugin add https://github.com/gofastercloud/demo-builder',
    hint: 'Installs the skill + demo-builder-mcp server into Claude Code.',
  },
  antigravity: {
    cmd: 'git clone https://github.com/gofastercloud/demo-builder.git ~/.gemini/config/skills/demo-builder',
    hint: 'Clones the skill into Antigravity; configure demo-builder-mcp via mcp_config.json.',
  },
  codex: {
    cmd: 'git clone https://github.com/gofastercloud/demo-builder.git ~/.codex/skills/demo-builder',
    hint: 'Clones the skill into Codex; add MCP with codex mcp add demo-builder.',
  },
  cli: {
    cmd: 'uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder doctor',
    hint: 'Runs the zero-install CLI immediately via uvx and checks local prerequisites.',
  },
};

const runtimeTabs = Array.from(document.querySelectorAll('.runtime-tab[role="tab"]'));
const heroCmdEl = document.getElementById('hero-cmd');
const heroHintEl = document.getElementById('hero-cmd-hint');

function activateRuntimeTab(selected) {
  const key = selected.getAttribute('data-runtime');
  const entry = key ? RUNTIME_COMMANDS[key] : null;
  runtimeTabs.forEach((tab) => {
    const isSelected = tab === selected;
    tab.setAttribute('aria-selected', String(isSelected));
    tab.tabIndex = isSelected ? 0 : -1;
  });
  if (entry && heroCmdEl) {
    heroCmdEl.textContent = entry.cmd;
  }
  if (entry && heroHintEl) {
    heroHintEl.textContent = entry.hint;
  }
}

runtimeTabs.forEach((tab) => {
  tab.addEventListener('click', () => activateRuntimeTab(tab));
  tab.addEventListener('keydown', (event) => {
    const idx = runtimeTabs.indexOf(tab);
    if (event.key === 'ArrowRight') {
      event.preventDefault();
      const next = runtimeTabs[(idx + 1) % runtimeTabs.length];
      activateRuntimeTab(next);
      next.focus();
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault();
      const prev = runtimeTabs[(idx - 1 + runtimeTabs.length) % runtimeTabs.length];
      activateRuntimeTab(prev);
      prev.focus();
    }
  });
});

/* ── 3. Accessible Tab Group Helper (Demo + MCP/CLI) ────────────────────── */
function wireTabGroup(tabSelector, panelSelector) {
  const tabs = Array.from(document.querySelectorAll(tabSelector));
  const panels = Array.from(document.querySelectorAll(panelSelector));
  if (!tabs.length) return () => {};

  function activate(selected) {
    const targetId = selected.getAttribute('aria-controls');
    tabs.forEach((tab) => {
      const isSelected = tab === selected;
      tab.setAttribute('aria-selected', String(isSelected));
      tab.tabIndex = isSelected ? 0 : -1;
    });
    panels.forEach((panel) => {
      const active = panel.id === targetId;
      panel.hidden = !active;
      const vid = panel.querySelector('video');
      if (vid && !active) vid.pause();
    });
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => activate(tab));
    tab.addEventListener('keydown', (event) => {
      const idx = tabs.indexOf(tab);
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        const next = tabs[(idx + 1) % tabs.length];
        activate(next);
        next.focus();
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
        activate(prev);
        prev.focus();
      }
    });
  });

  return activate;
}

const activateDemoTab = wireTabGroup('.demo-tabs .demo-tab[role="tab"]', '.demo-panel[role="tabpanel"]');
wireTabGroup('.ref-tabs .ref-tab[role="tab"]', '.ref-panel[role="tabpanel"]');

document.querySelectorAll('[data-activate-tab]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const targetId = btn.getAttribute('data-activate-tab');
    const targetTab = targetId ? document.getElementById(targetId) : null;
    if (targetTab) {
      activateDemoTab(targetTab);
      targetTab.focus();
    }
  });
});

/* ── 4. Showcase Video Ready / Fallback Handling ────────────────────────── */
const demoStage = document.getElementById('demo-stage');
const showcaseVideo = document.getElementById('showcase-video');
if (demoStage && showcaseVideo) {
  const markReady = () => {
    if (showcaseVideo.videoWidth > 0) {
      demoStage.classList.add('video-ready');
      showcaseVideo.removeAttribute('aria-hidden');
      showcaseVideo.removeAttribute('tabindex');
    }
  };
  showcaseVideo.addEventListener('loadedmetadata', markReady);
  showcaseVideo.addEventListener('loadeddata', markReady);
  if (showcaseVideo.readyState >= 1 && showcaseVideo.videoWidth > 0) {
    markReady();
  }
}

/* ── 5. Subtle Scroll Reveals ───────────────────────────────────────────── */
function initScrollReveals() {
  const targets = document.querySelectorAll('.reveal');
  if (prefersReducedMotion || !('IntersectionObserver' in window)) return;

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.remove('reveal-pending');
          entry.target.classList.add('reveal-visible');
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08, rootMargin: '0px 0px -24px 0px' },
  );

  targets.forEach((el) => {
    const rect = el.getBoundingClientRect();
    if (rect.top > window.innerHeight * 0.92) {
      el.classList.add('reveal-pending');
      observer.observe(el);
    }
  });
}

/* ── 6. Copy Helpers ────────────────────────────────────────────────────── */
document.querySelectorAll('[data-copy-target]').forEach((btn) => {
  btn.addEventListener('click', async () => {
    const targetId = btn.getAttribute('data-copy-target');
    const target = targetId ? document.getElementById(targetId) : null;
    if (!target) return;
    const text = (target.textContent || '').trim();
    try {
      await navigator.clipboard.writeText(text);
      const original = btn.textContent;
      btn.textContent = 'Copied ✓';
      btn.classList.add('copied');
      window.setTimeout(() => {
        btn.textContent = original;
        btn.classList.remove('copied');
      }, 1800);
    } catch {
      btn.textContent = 'Copy manually';
    }
  });
});

initScrollReveals();
