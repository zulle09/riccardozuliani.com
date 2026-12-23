// Shows BottleCRM in Italian. BottleCRM has English only, so this replaces the texts in the page
// as they appear, with the ones in italian.json. A text that is not there stays in English: after
// an update of BottleCRM the CRM keeps working, with its new texts still to translate.
//
// theme.mjs puts the dictionary in here and gives the result to the browser. It also runs it on
// the server, where only the first part, dates and amounts, has something to do.
(() => {
  // BottleCRM writes dates as in Britain and amounts as in the United States. Its calculations use
  // other formats, or the parts of a date, and those must not change.
  const { DateTimeFormat, NumberFormat } = Intl;
  Intl.DateTimeFormat = new Proxy(DateTimeFormat, {
    construct: (_, [locale, options]) =>
      new DateTimeFormat(locale === 'en-GB' && options?.month ? 'it-IT' : locale, options),
  });
  Intl.NumberFormat = new Proxy(NumberFormat, {
    construct: (_, [locale, options]) =>
      locale === 'en-US'
        ? new NumberFormat('it-IT', { useGrouping: 'always', ...options }) // 1.234, not 1234.
        : new NumberFormat(locale, options),
  });
  Number.prototype.toLocaleString = function (locale = 'en-US', options) {
    return new Intl.NumberFormat(locale, options).format(this);
  };

  // {"*": {English: Italian}, "/path": {only on the pages under it}, "selector": {only in it}}
  const scopes = Object.entries({{dictionary}})
    .sort(([a], [b]) => b.length - a.length) // The most specific first, and "*" last.
    .map(([where, texts]) => {
      const [, path, selector] = /^(\/\S*)? ?(.*)$/.exec(where === '*' ? '' : where);
      const exact = new Map();
      const patterns = [];
      for (const [english, italian] of Object.entries(texts)) {
        // {n} is a number, {us} one the server wrote as 1,234.50, {t} a text to translate in turn,
        // any other name a text to keep.
        const parts = english.split(/\{(\w+)\}/); // Fixed texts, with the names between them.
        if (parts.length === 1) {
          exact.set(english, italian);
          continue;
        }
        const fixed = parts.filter((_, i) => i % 2 === 0);
        const source = parts.map((part, i) => {
          if (i % 2) return /^(n|us)\d*$/.test(part) ? '([\\d.,]+)' : '(.+?)';
          return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        });
        patterns.push({
          test: new RegExp(`^${source.join('')}$`),
          names: parts.filter((_, i) => i % 2),
          italian,
          longest: fixed.reduce((a, b) => (b.length > a.length ? b : a)),
          weight: fixed.join('').length,
        });
      }
      patterns.sort((a, b) => b.weight - a.weight); // The most specific first.
      return { path, selector, exact, patterns };
    });

  // Where the CRM shows names and notes that people typed. A project called "Support" keeps its
  // name: here only the texts listed for these places are replaced.
  const typed =
    '.v2-record-title, a .v2-table-primary, a.v2-table-primary, td > span.v2-table-primary, ' +
    'td.v2-table-primary, td:first-child > div:not([class]), .v2-avatar, .goal-name, ' +
    '.person-name, .tb-name, .v2-cal-chip-text, .about, .description, .note, .comment';

  const lookUp = (text, { exact, patterns }, again) => {
    const found = exact.get(text);
    if (found !== undefined || text.length > 500) return found;
    for (const { test, names, italian, longest } of patterns) {
      const match = text.includes(longest) && test.exec(text);
      if (!match) continue;
      const values = {};
      names.forEach((name, i) => {
        const value = match[i + 1];
        if (/^t\d*$/.test(name)) values[name] = again(value);
        else if (/^us\d*$/.test(name)) values[name] = value.replace(/[.,]/g, (c) => (c === '.' ? ',' : '.'));
        else values[name] = value;
      });
      return italian.replace(/\{(\w+)\}/g, (_, name) => values[name]);
    }
  };

  // The Italian for the whole content of a text node or attribute, or the same text without one.
  const translate = (content, path = '/', isIn = () => false) => {
    const isTyped = isIn(typed);
    const again = (text) => {
      for (const scope of scopes) {
        if ((scope.path && !path.startsWith(scope.path)) || (isTyped && !scope.selector)) continue;
        const found = lookUp(text, scope, again);
        if (found !== undefined && (!scope.selector || isIn(scope.selector))) return found;
      }
      // "Draft · due tomorrow", ", last week", "(no account)", "Status:"
      if (text.includes(' · ')) return text.split(' · ').map(again).join(' · ');
      const [, before, inside, after] = /^([·,(+−-]? ?)(.*?)( ?[·,:)]?)$/s.exec(text);
      return before || after ? before + again(inside) + after : text;
    };
    const [, before, text, after] = /^([ \t\r\n]*)(.*?)([ \t\r\n]*)$/s.exec(content);
    return /[\p{L}\p{Sc}]/u.test(text) ? before + again(text.replace(/[ \t\r\n]+/g, ' ')) + after : content;
  };

  if (typeof document === 'undefined') {
    globalThis.crmItalian = translate; // For the tests.
    return;
  }

  // On a phone, tables show their headings from data-l.
  const attributes = ['title', 'aria-label', 'placeholder', 'alt', 'data-l'];
  // What people write, and code.
  const kept = '[translate=no], script, style, textarea, code, pre, .v2-macro-body';
  // What each text node and attribute was left with: its Italian can be the English of another.
  const done = new WeakMap();

  const show = (node, name, content, element, put) => {
    const known = done.get(node) ?? {};
    if (!content || content === known[name]) return;
    const italian = translate(content, location.pathname, (selector) => element.closest(selector));
    done.set(node, { ...known, [name]: italian });
    if (italian !== content) put(italian);
  };
  const showText = (node) => {
    const element = node.parentElement;
    if (!element || element.closest(kept)) return;
    show(node, 'text', node.data, element, (italian) => {
      // Without a value, an option sends its text.
      if (element.localName === 'option') element.value = element.value;
      node.data = italian;
    });
  };
  const showAttribute = (element, name) => {
    if (element.closest('[translate=no]')) return;
    show(element, name, element.getAttribute(name), element, (italian) => {
      element.setAttribute(name, italian);
    });
  };
  const showAll = (node) => {
    if (node.nodeType === Node.TEXT_NODE) return showText(node);
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    for (const name of attributes) if (node.hasAttribute(name)) showAttribute(node, name);
    node.childNodes.forEach(showAll);
  };

  const root = document.documentElement;
  root.lang = 'it';
  const observer = new MutationObserver((changes) => {
    for (const { type, target, addedNodes, attributeName } of changes) {
      if (type === 'childList') addedNodes.forEach(showAll);
      else if (type === 'attributes') showAttribute(target, attributeName);
      else showText(target);
    }
    observer.takeRecords(); // The changes just made here.
  });
  observer.observe(root, {
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: attributes,
    subtree: true,
  });

  // BottleCRM reads an amount written as 1234.50 only, and here it shows 1.234,50.
  document.addEventListener(
    'change',
    ({ target: field }) => {
      if (field.inputMode !== 'decimal' || field.type === 'number') return;
      const typed = field.value.trim();
      if (!/^-?([1-9]\d{0,2}(\.\d{3})+|\d+)(,\d+)?$/.test(typed)) return;
      const plain = typed.replaceAll('.', '').replace(',', '.');
      if (plain === typed) return;
      field.value = plain;
      field.dispatchEvent(new Event('input', { bubbles: true }));
    },
    true,
  );
})();
