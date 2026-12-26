const HLJS_URL =
  'https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11/es/highlight.min.js';
const MERMAID_URL =
  'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';

async function initHighlight() {
  const blocks = document.querySelectorAll('pre code[class*="language-"]');
  if (!blocks.length) return;
  try {
    const { default: hljs } = await import(HLJS_URL);
    blocks.forEach((el) => hljs.highlightElement(el));
  } catch {
    // Graceful fallback: keep plain monospace skeleton-ng code styling.
  }
}

function readThemeVars() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name) => cs.getPropertyValue(name).trim();
  const bg = v('--bg') || '#faf9f5';
  const surface = v('--surface') || '#ffffff';
  const text = v('--text') || '#15191e';
  const muted = v('--muted') || '#5c6672';
  const border = v('--border') || '#e3e0d6';
  const accent = v('--accent') || '#26456f';
  const sans = v('--sans') || 'sans-serif';

  return {
    fontFamily: sans,
    fontSize: '14px',
    background: surface,
    primaryColor: surface,
    primaryTextColor: text,
    primaryBorderColor: accent,
    secondaryColor: bg,
    secondaryTextColor: text,
    secondaryBorderColor: border,
    tertiaryColor: bg,
    tertiaryTextColor: text,
    tertiaryBorderColor: border,
    lineColor: muted,
    textColor: text,
    mainBkg: surface,
    nodeBorder: accent,
    actorBkg: surface,
    actorBorder: accent,
    actorTextColor: text,
    actorLineColor: border,
    signalColor: text,
    signalTextColor: text,
    labelBoxBkgColor: bg,
    labelBoxBorderColor: border,
    labelTextColor: text,
    noteBkgColor: bg,
    noteBorderColor: border,
    noteTextColor: text,
  };
}

async function initMermaid() {
  const blocks = Array.from(document.querySelectorAll('pre.mermaid'));
  if (!blocks.length) return;

  blocks.forEach((el) => {
    if (!el.dataset.source) el.dataset.source = el.textContent.trim();
  });

  let mermaid;
  try {
    ({ default: mermaid } = await import(MERMAID_URL));
  } catch {
    return;
  }

  let renderSeq = 0;
  async function renderAll() {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: 'strict',
      theme: 'base',
      themeVariables: readThemeVars(),
    });

    for (const el of blocks) {
      const id = `mermaid-svg-${++renderSeq}`;
      try {
        const { svg } = await mermaid.render(id, el.dataset.source);
        el.innerHTML = svg;
        el.classList.add('mermaid--rendered');
      } catch {
        el.textContent = el.dataset.source;
      }
    }
  }

  await renderAll();

  const observer = new MutationObserver(() => renderAll());
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme'],
  });
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!document.documentElement.hasAttribute('data-theme')) renderAll();
  });
}

initHighlight();
initMermaid();
