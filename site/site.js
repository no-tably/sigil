/* Sigil site — themes from YAML, the live-coding editor, the 3D background of
   view planes and the view strip that brings each forward, and the playground
   (the repo's own Python, run by Pyodide).
   No dependencies. The background frames are the viewer's own output (frames.json,
   made by build_site.py), coloured by theme role so they follow a theme change. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // Reduced motion can change while the page is open: listeners stop the tilt
  // and pause the typing.
  const motionQuery = matchMedia("(prefers-reduced-motion: reduce)");
  let reduceMotion = motionQuery.matches;
  const motionListeners = [];
  motionQuery.addEventListener?.("change", (e) => {
    reduceMotion = e.matches;
    motionListeners.forEach((fn) => fn(reduceMotion));
  });

  // Symbols Departure Mono lacks: they fall back to another font inside a fixed
  // 1ch cell (.fb), so a row's columns stay aligned. index.html loads the fallback
  // font for exactly these characters.
  const FALLBACK = /[↺↻⇱↩⇢∗▸▾◀▶◆◇◉○◎●✖✱◦✦✓ƀ‥≋∥⊘✕⎫⎪⎭①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]/g;
  const wrapFallback = (html) => html.replace(FALLBACK, '<span class="fb">$&</span>');

  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
  };

  // ------------------------------------------------------------------ cells
  // Packed rows are cure's Wire (format 2), as `sigil frames` sends the panes:
  // every code point of a row's text is one terminal cell — a wide cluster its
  // first code point then WIRE_TAIL, any other cluster its first code point —
  // and a row's side table ([[column, cluster], …], the frame's "clusters")
  // gives the whole cluster where it is longer (a mark, a ZWJ sequence, a
  // flag). So a row's width is its code points, and its text as drawn is each
  // cell's cluster with the tails left out (cure measured it; nothing here does).
  const WIRE_TAIL = "\u0000";
  /** The columns a packed run takes: its code points. */
  const cells = (s) => [...String(s)].length;
  /** A packed row's runs as [text as drawn, style id]: each cell its cluster
      from the side table `table` (or its own code point), tails dropped. */
  function drawnRuns(row, table) {
    const whole = new Map(table || []);
    let x = 0;
    return row.map(([text, sid]) => {
      let out = "";
      for (const ch of String(text)) {
        if (ch !== WIRE_TAIL) out += whole.get(x) ?? ch;
        x++;
      }
      return [out, sid];
    });
  }

  // ------------------------------------------------------------------ YAML subset
  // cure's theme grammar (cure.draw.theme.parse, which sigil/present/themes.py reads
  // through; its docstring is the contract, tests/fixtures/yaml_cases.json checks both):
  // nested maps by space indentation, plain / "JSON-escaped" / 'single-quoted' scalars,
  // # comments; keys are dot-joined segments of ASCII letters, digits, _ and - (a dotted
  // key is a path: `a.b: x` is `a:` / `  b: x`). Control characters, lists, flow
  // collections, tabs in the indent, bad, duplicate and empty keys, a plain value
  // starting with # or a YAML indicator are errors, in cure's words. parseLeaves gives
  // cure's flat Raw (path -> value and line); nest reads it back into maps as themes.py
  // does, which adds its two errors: maps nested more than MAX_DEPTH deep, and a path
  // that is both a value and a map. Maps have no prototype, so a key like __proto__ is
  // just a key.

  const MAX_DEPTH = 16;                                // as themes.MAX_DEPTH
  const KEY = /^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$/; // as cure's parse.KEY
  const INDICATORS = "[{|>&*!%@`";                     // a plain value may not start with these

  // What Python's str.isspace() calls whitespace (BMP), for the indent check.
  const PY_SPACE = /[\t\n\v\f\r\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/;
  const stripTabs = (s) => s.replace(/^[ \t]+|[ \t]+$/g, "");
  const isControl = (ch) => { const c = ch.charCodeAt(0); return c < 0x20 || (c >= 0x7f && c <= 0x9f); };
  const controlIn = (s, tabOk) => [...s].find((ch) => isControl(ch) && !(tabOk && ch === "\t"));
  const controlError = (ch) => `control character U+${ch.charCodeAt(0).toString(16).toUpperCase().padStart(4, "0")}`;

  /** s[i] opens a quote: the index just past its close (s.length if unclosed). */
  function skipQuoted(s, i) {
    const q = s[i];
    i++;
    while (i < s.length) {
      const ch = s[i];
      if (q === '"' && ch === "\\") { i += 2; continue; }
      if (ch === q) {
        if (q === "'" && s[i + 1] === "'") { i += 2; continue; }
        return i + 1;
      }
      i++;
    }
    return s.length;
  }

  /** [the line without its comment, the character after the comment's # ("" at the
      end of the line, null when there was no comment)]. */
  function stripComment(line) {
    let i = 0;
    while (i < line.length) {
      const ch = line[i];
      if ((ch === '"' || ch === "'") && (i === 0 || " \t:".includes(line[i - 1]))) {
        i = skipQuoted(line, i);
        continue;
      }
      if (ch === "#" && (i === 0 || line[i - 1] === " " || line[i - 1] === "\t")) {
        return [line.slice(0, i), line.slice(i + 1, i + 2)];
      }
      i++;
    }
    return [line, null];
  }

  function singleQuoted(text, fail) {
    let out = "";
    for (let i = 1; i < text.length; i++) {
      if (text[i] !== "'") { out += text[i]; continue; }
      if (text[i + 1] === "'") { out += "'"; i++; continue; }
      if (i + 1 !== text.length) throw fail("text after a closing single quote");
      return out;
    }
    throw fail("unclosed single-quoted string");
  }

  function scalar(text, fail) {
    let value;
    if (text[0] === '"') {
      try { value = JSON.parse(text); } catch { value = null; }
      if (typeof value !== "string") throw fail("malformed double-quoted string");
    } else if (text[0] === "'") {
      value = singleQuoted(text, fail);
    } else if (text && INDICATORS.includes(text[0])) {
      throw fail(`quote a value that starts with ${text[0]}`);
    } else {
      value = text;
    }
    const bad = controlIn(value, false);
    if (bad !== undefined) throw fail(controlError(bad));
    return value;
  }

  /** The key/value colon (followed by a space, a tab or the end), past a quoted key; -1 if none. */
  function separator(body) {
    for (let i = body[0] === '"' || body[0] === "'" ? skipQuoted(body, 0) : 0; i < body.length; i++) {
      if (body[i] === ":" && (i + 1 === body.length || body[i + 1] === " " || body[i + 1] === "\t")) return i;
    }
    return -1;
  }

  /** cure's Raw of a theme text: a Map "a.b" -> { path, value, source, line }, in order. */
  function parseLeaves(text, source = "theme") {
    if (text[0] === "\ufeff") text = text.slice(1);
    const leaves = new Map();
    const stack = [[0, [], new Set()]];                // [indent, path, keys seen], innermost last
    let pending = null;                                // [indent, path, line] of a `key:` that may open a map
    let first = true;
    const leaf = (n, path, value) => {
      const key = path.join(".");
      if (leaves.has(key)) throw new Error(`${source}:${n}: duplicate key '${key}'`);
      leaves.set(key, { path, value, source, line: n });
    };
    text.replace(/\r\n/g, "\n").split("\n").forEach((raw, i) => {
      const n = i + 1;
      const fail = (reason) => new Error(`${source}:${n}: ${reason}`);
      const ctl = controlIn(raw, true);
      if (ctl !== undefined) throw fail(controlError(ctl));
      let [line, hashed] = stripComment(raw);
      line = line.replace(/[ \t]+$/, "");
      if (!line) return;
      const indent = line.length - line.replace(/^ +/, "").length;
      if (PY_SPACE.test(line[indent])) throw fail("indent with spaces only");
      const body = line.slice(indent);
      if (body === "-" || /^(- |\[|\{)/.test(body)) throw fail("lists and flow collections are not supported");
      if (pending) {
        const [pIndent, pPath, pLine] = pending;
        pending = null;
        if (indent > pIndent) stack.push([indent, pPath, new Set()]);
        else leaf(pLine, pPath, "");
      }
      while (indent < stack[stack.length - 1][0]) stack.pop();
      if (indent !== stack[stack.length - 1][0]) {
        throw fail(first ? "top-level keys start at column 0" : "inconsistent indentation");
      }
      first = false;
      const sep = separator(body);
      if (sep < 0) throw fail("expected `key: value`");
      let key = stripTabs(body.slice(0, sep));
      if (key[0] === '"' || key[0] === "'") key = scalar(key, fail);
      if (!key) throw fail("empty key");
      if (!KEY.test(key)) throw fail("bad key");
      const value = stripTabs(body.slice(sep + 1));
      const [, path, keys] = stack[stack.length - 1];
      if (keys.has(key)) throw fail(`duplicate key '${key}'`);
      keys.add(key);
      const full = [...path, ...key.split(".")];
      if (value) leaf(n, full, scalar(value, fail));
      else if (hashed && /^[A-Za-z0-9]$/.test(hashed)) throw fail("a value starting with # must be quoted");
      else pending = [indent, full, n];
    });
    if (pending) leaf(pending[2], pending[1], "");
    return leaves;
  }

  /** cure's Raw read back into nested maps (themes._tree). */
  function nest(leaves) {
    const root = Object.create(null);
    for (const { path, value, source, line } of leaves.values()) {
      if (path.length - 1 > MAX_DEPTH) throw new Error(`${source}:${line}: maps nested more than ${MAX_DEPTH} deep`);
      let node = root;
      path.forEach((key, k) => {
        const last = k === path.length - 1;
        if (typeof node[key] === "string" || (last && key in node)) {
          throw new Error(`${source}:${line}: '${path.slice(0, k + 1).join(".")}' is both a value and a map`);
        }
        if (last) node[key] = value;
        else node = key in node ? node[key] : (node[key] = Object.create(null));
      });
    }
    return root;
  }

  function parseYaml(text, source = "theme") {
    return nest(parseLeaves(text, source));
  }

  // ------------------------------------------------------------------ themes

  /** cure's merge: `over` laid on `base`; a leaf of over drops the base's leaves below it. */
  const merge = (base, over) => {
    const covered = new Set(over.keys());
    const out = new Map();
    for (const [key, leaf] of base) {
      if (!leaf.path.slice(0, -1).some((_, i) => covered.has(leaf.path.slice(0, i + 1).join(".")))) out.set(key, leaf);
    }
    for (const [key, leaf] of over) out.set(key, leaf);
    return out;
  };

  // The limits and readings of themes.py: a file over MAX_BYTES or not UTF-8, an
  // `extends` chain of more than MAX_EXTENDS themes, a palette cycle or unknown $name
  // are errors (the theme is not applied); an entry sigil's own theme would not read
  // (themes.problems) sets no variable, so the page keeps sigil's own value there.
  const MAX_EXTENDS = 16;                              // as themes.MAX_EXTENDS
  const MAX_BYTES = 1024 * 1024;                       // as themes.MAX_BYTES
  const HEX = /^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})$/;  // as themes.HEX_RE
  const CSS_NAME = /^[A-Za-z0-9_-]+$/;                 // a key that names a CSS variable
  const CSS_VALUE = /^[^;{}]+$/;                       // as build_site.theme_css
  const isMap = (v) => v !== null && typeof v === "object";
  const own = (map, key) => Object.prototype.hasOwnProperty.call(map, key);

  /** A theme file's text, as themes.load_raw reads it. */
  async function themeText(res, source) {
    const buf = await res.arrayBuffer();
    if (buf.byteLength > MAX_BYTES) throw new Error(`${source}: larger than ${MAX_BYTES} bytes; not a theme`);
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(buf);
    } catch {
      throw new Error(`${source}: cannot read theme: not UTF-8`);
    }
  }

  /** A theme's leaves with its `extends` laid under them (themes._chain, by name). */
  async function loadThemeLeaves(name, seen) {
    if (seen.includes(name)) throw new Error(`theme extends cycle at ${name}`);
    if (seen.length >= MAX_EXTENDS) throw new Error(`${name}.yaml: an extends chain longer than ${MAX_EXTENDS} themes`);
    const res = await fetch(`themes/${encodeURIComponent(name)}.yaml`);
    if (!res.ok) throw new Error(`theme ${name}: HTTP ${res.status}`);
    let leaves = parseLeaves(await themeText(res, `${name}.yaml`), `${name}.yaml`);
    if ([...leaves.values()].some((l) => l.path[0] === "extends" && l.path.length > 1)) {
      throw new Error(`${name}.yaml: extends must be a theme name or path, not a map`);
    }
    const parent = leaves.has("extends") ? leaves.get("extends").value : "";
    leaves = new Map([...leaves].filter(([, l]) => l.path[0] !== "extends"));
    if (parent) leaves = merge(await loadThemeLeaves(parent, [...seen, name]), leaves);
    return leaves;
  }

  /** A theme with `extends` applied but $refs left in place, as themes.load_raw. */
  async function loadThemeRaw(name) {
    return nest(await loadThemeLeaves(name, []));
  }

  /** The theme with every "$name" replaced by palette.name, as themes.resolve does. */
  function resolveTheme(theme, source) {
    const palette = own(theme, "palette") ? theme.palette : Object.create(null);
    if (!isMap(palette)) throw new Error(`${source}: palette must be a map of name: colour`);
    const colour = (value) => {
      const seen = new Set();
      while (typeof value === "string" && value.startsWith("$")) {
        const name = value.slice(1);
        if (seen.has(name)) throw new Error(`${source}: palette cycle through $${name}`);
        if (!own(palette, name)) throw new Error(`${source}: unknown palette colour $${name}`);
        value = palette[name];
        if (typeof value !== "string") throw new Error(`${source}: palette.${name} is a map, not a colour`);
        seen.add(name);
      }
      return value;
    };
    const walk = (node) => {
      if (!isMap(node)) return colour(node);
      const out = Object.create(null);
      for (const [k, v] of Object.entries(node)) out[k] = walk(v);
      return out;
    };
    return walk(theme);
  }

  /** A number from 0 to 1 (themes._fraction), else null. */
  function fraction(text) {
    const k = typeof text === "string" && text.trim() ? Number(text) : NaN;
    return k >= 0 && k <= 1 ? k : null;
  }

  /** [CSS property, value] for each entry of a raw theme that sigil's own resolved
      theme `ref` reads (themes.problems): a section of it, a role of it (any role in
      palette and kinds), a colour where sigil's is one, a number from 0 to 1 where
      sigil's is one, never a value that could leave its declaration. A $ref stays
      var(--palette-…), so a role follows its palette colour. Throws as resolveTheme. */
  function themeVars(raw, ref, source) {
    const resolved = resolveTheme(raw, source);
    const out = [];
    for (const [section, entries] of Object.entries(raw)) {
      const known = own(ref, section) ? ref[section] : null;
      if (!isMap(entries) || !isMap(known) || !CSS_NAME.test(section)) continue;
      const anyRole = section === "palette" || section === "kinds";
      for (const [role, value] of Object.entries(entries)) {
        if (typeof value !== "string" || !CSS_NAME.test(role)) continue;
        if (!own(known, role) && !anyRole) continue;
        const like = own(known, role) ? known[role] : "#000000";
        const got = resolved[section][role];
        if (typeof like !== "string") continue;
        if (HEX.test(like) && !HEX.test(got)) continue;
        if (fraction(like) !== null && fraction(got) === null) continue;
        if (!CSS_VALUE.test(value)) continue;
        if (value.startsWith("$") && !CSS_NAME.test(value.slice(1))) continue;
        const css = value.startsWith("$") ? `var(--palette-${value.slice(1)})` : value;
        out.push([`--${section}-${role.replace(/_/g, "-")}`, css]);
      }
    }
    return out;
  }

  let appliedVars = [];
  function applyTheme(theme, ref, source) {
    const vars = themeVars(theme, ref, source);        // throws before anything changes
    const style = document.documentElement.style;
    appliedVars.forEach((v) => style.removeProperty(v));
    appliedVars = [];
    style.colorScheme = "";
    for (const [prop, css] of vars) {
      style.setProperty(prop, css);
      appliedVars.push(prop);
    }
    if (theme.type === "dark" || theme.type === "light") style.colorScheme = theme.type;
    document.documentElement.dataset.theme = typeof theme.name === "string" ? theme.name : "";
  }

  async function initThemes() {
    const select = $("#theme");
    let request = 0;                                   // the latest choice wins a load race
    try {
      const res = await fetch("themes/index.yaml");
      if (res.ok) {
        const index = parseYaml(await themeText(res, "index.yaml"), "index.yaml").themes || {};
        select.innerHTML = Object.entries(index)
          .map(([name, label]) => `<option value="${esc(name)}">${esc(label)}</option>`).join("");
      }
    } catch { /* keep the built-in option */ }
    let ref = null;                                    // sigil's own theme, resolved: what a theme may set
    const sigilRef = async () => ref || (ref = resolveTheme(await loadThemeRaw("sigil"), "sigil.yaml"));
    const wanted = new URLSearchParams(location.search).get("theme") || store.get("sigil-theme") || "sigil";
    if ([...select.options].some((o) => o.value === wanted)) select.value = wanted;
    const use = async (name, save) => {
      const id = ++request;
      try {
        const [base, theme] = await Promise.all([sigilRef(), loadThemeRaw(name)]);
        if (id !== request) return;
        applyTheme(theme, base, `${name}.yaml`);
        if (save) store.set("sigil-theme", name);     // only a choice made here, not ?theme=
      } catch (err) {
        console.warn(err);
      }
    };
    select.addEventListener("change", () => use(select.value, true));
    await use(select.value, false);
  }

  // ------------------------------------------------------------------ logo

  const GLYPH_KIND = { "[": "service", "{": "data", "<": "event", "(": "actor", "|": "store" };

  function drawLogo() {
    const name = new URLSearchParams(location.search).get("logo") || document.body.dataset.logo;
    const tpl = $(`template[data-logo="${CSS.escape(name)}"]`) || $("template[data-logo]");
    if (!tpl) return;
    const art = tpl.content.textContent;
    // An optional mask (same shape as the art) marks cells drawn in the accent colour.
    const maskTpl = $(`template[data-logo-mask="${CSS.escape(tpl.dataset.logo)}"]`);
    const code = new Array(art.length).fill(" ");
    if (maskTpl) {
      const rows = maskTpl.content.textContent.split("\n");
      let line = 0, col = 0;
      for (let i = 0; i < art.length; i++) {
        if (art[i] === "\n") { line++; col = 0; continue; }
        const c = (rows[line] || "")[col] || " ";
        code[i] = /^[a-z0-9]$/.test(c) ? c : " ";      // it becomes a class name
        col++;
      }
    }
    const re = /([[{<(|])([A-Z])([\]}>)|])|([·◦])|([✦◆◇])|([─~═!?✱]?▶)|([▀-▟]+)|(●)/g;
    const tokens = (text) => {          // unmasked art: colour by what the characters are
      let html = "", last = 0, m;
      re.lastIndex = 0;
      while ((m = re.exec(text))) {
        html += esc(text.slice(last, m.index));
        if (m[1]) {
          const k = GLYPH_KIND[m[1]];
          html += `<span class="g-${k}">${esc(m[1])}</span><span class="letter">${m[2]}</span><span class="g-${k}">${esc(m[3])}</span>`;
        } else if (m[4]) html += `<span class="dot">${m[4]}</span>`;
        else if (m[5]) html += `<span class="star">${m[5]}</span>`;
        else if (m[6]) html += `<span class="arrow">${esc(m[6])}</span>`;
        else if (m[7]) html += `<span class="mark">${m[7]}</span>`;
        else html += `<span class="via">●</span>`;
        last = re.lastIndex;
      }
      return html + esc(text.slice(last));
    };
    // masked cells take their code's colour; the rest go through tokens()
    let html = "";
    for (let i = 0; i < art.length;) {
      let j = i;
      while (j < art.length && code[j] === code[i] && art[j] !== "\n") j++;
      if (j === i) j = i + 1;                          // a newline
      const text = art.slice(i, j);
      html += code[i] === " " || text === "\n" ? tokens(text) : `<span class="k-${code[i]}">${esc(text)}</span>`;
      i = j;
    }
    $("#logo").innerHTML = wrapFallback(html);
    $("#logo").dataset.logo = tpl.dataset.logo;
  }

  // ------------------------------------------------------------------ highlighter
  // Token roles match highlight/sigil.tmTheme; colours come from --syntax-*.

  const RULES = [
    ["comment", /(?<=^|\s)#(?!!).*$/y],
    ["string", /"(?:[^"\\]|\\.)*"/y],
    ["ref", /\$\{[^}]*\}/y],
    ["branch", /\\-(?:\*-?)?(?:\(\d+\)-|\{[^}]*\}-)?(?:->|[>&?$@!=_])?/y],
    ["operator", /<=>|<->|\]>\[|->|~>|=>|!>|\?>|\*>|:=|&\?|&|-(?=<)/y],
    ["modifier", /@[A-Za-z_][\w-]*(?:\([^)]*\))?/y],
    ["hole", /(?<![\w\]})>|])\?(?![\w>])/y],          // a `?` standing alone
    ["modifier", /!(?!=)|\?/y],                        // critical `!`, optional `?` (link?, {Meta}?)
    ["cardinality", /[×^]\d+(?:@\w+)?/y],
    ["glyph", /[~*]?(?:\[[^\]\s][^\]]*\]|\{[^}\s][^}]*\}|<[A-Za-z?_][^>]*>|(?<!\w)\([^)\s][^)]*\)|\|[^|\s][^|]*\|)/y],
    ["keyword", /\b(?:state|loop|parallel|branch)\b/y],
    ["number", /\b\d+(?:\.\d+)?\b/y],
    ["punct", /[:,/]/y],
    ["tag", /[A-Za-z_][\w.]*/y],
  ];

  function glyphHtml(tok) {
    const lead = tok.match(/^[~*]?/)[0];
    const open = tok[lead.length];
    const close = tok[tok.length - 1];
    const name = tok.slice(lead.length + 1, -1);
    const nameCls = name === "?" ? "t-hole" : "t-name";
    return (lead ? `<span class="t-operator">${esc(lead)}</span>` : "") +
      `<span class="t-glyph">${esc(open)}</span><span class="${nameCls}">${esc(name)}</span>` +
      `<span class="t-glyph">${esc(close)}</span>`;
  }

  function highlight(line) {
    if (/^\s*#!/.test(line)) return `<span class="t-shebang">${esc(line)}</span>`;
    const sec = line.match(/^(\s*)(---)(\s*)(.*?)(\s*)(---)(\s*)$/);
    if (sec) {
      return `${sec[1]}<span class="t-rails">---</span>${sec[3]}<span class="t-section">${esc(sec[4])}</span>` +
        `${sec[5]}<span class="t-rails">---</span>`;
    }
    let out = "", i = 0;
    outer: while (i < line.length) {
      for (const [role, re] of RULES) {
        re.lastIndex = i;
        const m = re.exec(line);
        if (m && m[0]) {
          out += role === "glyph" ? glyphHtml(m[0]) : `<span class="t-${role}">${esc(m[0])}</span>`;
          i += m[0].length;
          continue outer;
        }
      }
      out += esc(line[i]);
      i++;
    }
    return out;
  }

  // ------------------------------------------------------------------ frames

  /** A frame colour as CSS: "#hex", a theme role ("kinds-service") or a tinted
      role derived from one ("tint:", "muted:", "trail:", "faint:" + a role); anything
      else is dropped (it goes into <style>). */
  function roleCss(role) {
    if (typeof role !== "string") return null;
    if (/^#[0-9a-f]{3,8}$/i.test(role)) return role;
    const m = role.match(/^(tint:|muted:|trail:|faint:)?([a-z0-9-]+)$/);
    if (!m) return null;
    const muted = `hsl(from var(--${m[2]}) h calc(s * var(--ui-name-saturation)) l)`;
    if (m[1] === "tint:") return `color-mix(in srgb, var(--${m[2]}) calc(var(--ui-fill) * 100%), var(--palette-bg))`;
    if (m[1] === "muted:") return muted;
    // a sim run's wires: taken before (trail) and never taken (faint), faded toward bg
    if (m[1] === "trail:") return `color-mix(in srgb, var(--${m[2]}) calc(var(--ui-sim-trail) * 100%), var(--palette-bg))`;
    if (m[1] === "faint:") return `color-mix(in srgb, ${muted} calc(var(--ui-sim-faint) * 100%), var(--palette-bg))`;
    return `var(--${m[2]})`;
  }

  function installFrameStyles(styles) {
    const css = styles.map(([fg, bg, bold], i) => {
      const parts = [];
      const fgCss = roleCss(fg), bgCss = roleCss(bg);
      if (fgCss) parts.push(`color:${fgCss}`);
      if (bgCss) parts.push(`background:${bgCss}`);
      if (bold) parts.push("font-weight:700");
      return parts.length ? `.f${i}{${parts.join(";")}}` : "";
    }).join("\n");
    const el = document.createElement("style");
    el.textContent = css;
    document.head.appendChild(el);
  }

  const frameHtml = (rows, tables) => rows.map((row, y) =>
    drawnRuns(row, tables && tables[y]).map(([text, sid]) =>
      `<span class="f${Number(sid)}">${wrapFallback(esc(text))}</span>`).join(""))
    .join("\n");

  // ------------------------------------------------------------------ scene
  // A plane per view (the viewer's order) in the 3D background from the start,
  // each playing the viewer's frames as the editor types. Below the editor, a strip
  // of short sections (#views .vsec), one per view: the one across the reading
  // line pulls ITS plane forward beside its text (larger, sharper, still a
  // little tilted) while the others slide aside and back, dimmer, in order —
  // seen ones above, coming ones below. Outside the strip the planes settle
  // home. CSS transitions do the moving; JS only sets targets (placePlane).

  const PLANES = ["graph", "tree", "flow", "run"];
  const PLANE_LABEL = {
    graph: "sigil view · graph", tree: "sigil view · tree", flow: "sigil view · flow", run: "sigil view · run",
  };
  // home: the hero arrangement — tree near, graph behind it, flow and run
  // further back above them, dimmer and softer (d: blur, o: opacity)
  const HOME = {
    graph: { x: "-27vw", y: "8vh", z: -340, ry: 18, d: 1.2, o: 0.8 },
    tree: { x: "27vw", y: "14vh", z: -40, ry: -16, d: 0.7, o: 0.85 },
    flow: { x: "24vw", y: "-30vh", z: -900, ry: -22, d: 2.2, o: 0.5 },
    run: { x: "-26vw", y: "-32vh", z: -1150, ry: 22, d: 2.8, o: 0.4 },
  };
  const HOME_SMALL = {
    graph: { x: "-10vw", y: "6vh", z: -640, ry: 18, d: 1.2, o: 0.38 },
    tree: { x: "10vw", y: "16vh", z: -340, ry: -16, d: 0.8, o: 0.4 },
    flow: { x: "12vw", y: "-26vh", z: -1100, ry: -20, d: 2.2, o: 0.26 },
    run: { x: "-12vw", y: "-30vh", z: -1300, ry: 20, d: 2.8, o: 0.2 },
  };
  const isSmall = () => innerWidth < 700;

  function placePlane(el, p) {
    el.style.setProperty("--x", p.x);
    el.style.setProperty("--y", p.y);
    el.style.setProperty("--z", `${p.z}px`);
    el.style.setProperty("--ry", `${p.ry || 0}deg`);
    el.style.setProperty("--rx", `${p.rx || 0}deg`);
    el.style.setProperty("--d", p.d);
    el.style.setProperty("--o", p.o);
  }

  // the gap kept between a phone's lead plane and the nav above / text below (px)
  const ROOM_GAP = 10;

  /** The lead plane's place: right of the text column on a desktop; on a phone
      the room between the nav and the section's text ({top, bottom}, viewport
      px), so the plane never lies under the text. w × h is the box it is fitted
      to (layout px). */
  function leadBox(small, room) {
    if (!small) return { x: "16vw", y: "1vh", w: innerWidth * 0.58, h: innerHeight * 0.7, ry: -9, rx: 3 };
    const top = room.top + ROOM_GAP, bottom = Math.max(top + 40, room.bottom - ROOM_GAP);
    return { x: "0px", y: `${Math.round((top + bottom - innerHeight) / 2)}px`,
             w: innerWidth * 0.92, h: bottom - top, ry: -4, rx: 4 };
  }

  /** A plane k sections away from the lead (k < 0: seen, above; k > 0: coming,
      below), further back and dimmer the further it is. */
  function aside(k, small) {
    const a = Math.abs(k), s = Math.sign(k);
    return small   // a phone's coming planes wait unseen below, out from under the text
      ? { x: `${s * 6}vw`, y: `${s * (34 + 10 * a)}vh`, z: -900 - 250 * a, ry: -12, rx: s * -10,
          d: 2.4 + a, o: s < 0 ? 0.14 / a : 0 }
      : { x: `${40 + 3 * a}vw`, y: `${s * (30 + 12 * a)}vh`, z: -700 - 260 * a, ry: -30, rx: s * -8,
          d: 2 + 0.8 * a, o: 0.42 / a };
  }

  /** The scale that fits a plane's layout size (transforms aside) into w × h,
      at most `max`. */
  function fitScale(el, w, h, max = 1.25) {
    const ew = el.offsetWidth, eh = el.offsetHeight;
    return ew && eh ? Math.min(w / ew, h / eh, max) : 1;
  }

  /** The four planes, at home. scene.lead(name | null) brings one forward (null:
      all home); scene.refit() after a plane's frame or the window changes.
      phoneRoom(name) is the room a phone's lead plane may fill (leadBox). */
  function buildScene(phoneRoom) {
    const stage = $("#stage");
    const planes = {};
    for (const name of PLANES) {
      const el = document.createElement("pre");
      el.className = `plane view v-${name}`;
      el.innerHTML = `<span class="label">${esc(PLANE_LABEL[name])}</span><div class="frame"></div>`;
      stage.appendChild(el);
      planes[name] = el;
    }
    let active = null;
    const layout = () => {
      const small = isSmall();
      const at = PLANES.indexOf(active);
      PLANES.forEach((name, i) => {
        const el = planes[name];
        let p, s;
        if (active === null) {
          p = (small ? HOME_SMALL : HOME)[name];
          s = 1;
        } else if (name === active) {
          const b = leadBox(small, small ? phoneRoom(name) : null);
          p = { x: b.x, y: b.y, z: 0, ry: b.ry, rx: b.rx, d: 0, o: 1 };
          s = fitScale(el, b.w, b.h);
        } else {
          p = aside(i - at, small);
          s = small ? 0.8 : 0.9;
        }
        placePlane(el, p);
        el.style.setProperty("--s", s.toFixed(4));
        el.classList.toggle("lead", name === active);
      });
    };
    layout();
    addEventListener("resize", layout);
    initTilt(stage, () => (active ? 0.35 : 1));
    initSceneFade($("#scene"));
    return {
      planes,
      lead(name) { active = name; layout(); },
      refit(name) { if (name === active) layout(); },
    };
  }

  /** Drift + pointer tilt, eased by the stage's CSS transition (1.8 s, so it
      settles before the next 2 s tick), scaled by k() (less while a plane leads).
      Off with reduced motion or a hidden tab. */
  function initTilt(stage, k) {
    let px = 0, py = 0, timer = null;
    const onPointer = (e) => {
      px = e.clientX / innerWidth - 0.5;
      py = e.clientY / innerHeight - 0.5;
    };
    const tilt = () => {
      const t = performance.now() / 1000;
      const ry = (px * 5 + Math.sin(t / 9) * 2.5) * k();
      const rx = (-py * 4 + Math.cos(t / 11) * 1.5) * k();
      stage.style.transform = `rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
    };
    const start = () => {
      if (timer || reduceMotion || document.hidden) return;
      addEventListener("pointermove", onPointer, { passive: true });
      tilt();
      timer = setInterval(tilt, 2000);
    };
    const stop = () => {
      clearInterval(timer);
      timer = null;
      removeEventListener("pointermove", onPointer);
    };
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) stop();
      else start();
    });
    motionListeners.push((reduce) => {
      if (reduce) {
        stop();
        stage.style.transform = "";
      } else {
        start();
      }
    });
    start();
  }

  /** The background dims once the view strip is behind you: #scene's own
      opacity, once per frame. */
  function initSceneFade(scene) {
    let queued = false;
    const fade = () => {
      queued = false;
      const strip = $("#views");
      const from = strip ? strip.offsetTop + strip.offsetHeight - innerHeight * 0.6 : 0;
      const k = Math.min(Math.max(scrollY - from, 0) / innerHeight, 1);
      scene.style.opacity = (1 - 0.6 * k).toFixed(3);
    };
    addEventListener("scroll", () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(fade);
    }, { passive: true });
    fade();
  }

  /** Frames into the planes. hero(name, id): the typing's frame for a view; a
      plane a section has claimed keeps its own until released (it then takes
      the typing's latest). A swap fades the old frame out first (instant with
      reduced motion, or when asked). onPaint(name) after each paint. */
  function frameDisplay(data, planes, onPaint) {
    const st = {};
    for (const n of PLANES) st[n] = { hero: null, claimed: false, shown: null, timer: null };
    function paint(name, id, instant = false) {
      const s = st[name], el = planes[name], rows = data.frames[id];
      if (!rows || s.shown === id) return;
      s.shown = id;
      const swap = () => {
        $(".frame", el).innerHTML = frameHtml(rows, (data.clusters || {})[id]);
        el.classList.remove("swap");
        onPaint(name);
      };
      clearTimeout(s.timer);
      if (instant || reduceMotion) {
        swap();
        return;
      }
      el.classList.add("swap");
      s.timer = setTimeout(swap, 140);
    }
    return {
      hero(name, id) {
        st[name].hero = id;
        if (!st[name].claimed) paint(name, id);
      },
      claim(name, id, instant) {
        st[name].claimed = true;
        paint(name, id, instant);
      },
      release(name) {
        st[name].claimed = false;
        if (st[name].hero !== null) paint(name, st[name].hero);
      },
    };
  }

  /** A `sigil view` command with its --sim scenario set to the one playing. */
  const withSim = (cmd, scenario) => cmd.replace(/--sim \S+/, `--sim ${scenario}`);

  /** The playground's scenario menu: off, then each scenario as an option (name ·
      label), those in a group (the overlaps: entries started at a tick) gathered
      under it in the order the groups first appear. */
  function scenarioOptions(scenarios) {
    const option = (s) => `<option value="${esc(s.name)}">${esc(s.name)}${s.label ? ` · ${esc(s.label)}` : ""}</option>`;
    const groups = new Map();
    for (const s of scenarios.filter((x) => x.group)) {
      if (!groups.has(s.group)) groups.set(s.group, []);
      groups.get(s.group).push(s);
    }
    return `<option value="">— off —</option>` + scenarios.filter((s) => !s.group).map(option).join("") +
      [...groups].map(([g, ss]) => `<optgroup label="${esc(g)}">${ss.map(option).join("")}</optgroup>`).join("");
  }

  /** A run's narration line: its label, the viewer's words for the frame, and the
      outcome on the last frame. */
  function runSayHtml(run, i) {
    const f = run.frames[i];
    const end = i === run.frames.length - 1 ? ` — <b>${esc(run.outcome)}</b>` : "";
    return `<span class="run-name">${esc(run.label)}</span> ${esc(f.say || "")}${end}`;
  }

  // the run section's pace: ms a frame, and the pause after a run's last frame
  const RUN_STEP = 360;
  const RUN_HOLD = 2800;

  /** The runs (data.runs) played one after another into the run plane (el),
      the narration in sayEl, cmdEl's command naming the run playing. While
      they play the plane's frame keeps the size of their largest frame, so its
      fit holds still as the timeline grows.
      Reduced motion: the last run's last frame, still. */
  function runLoop(data, disp, el, sayEl, cmdEl) {
    const runs = data.runs || [];
    const cmd = cmdEl ? cmdEl.textContent : "";
    const frame = $(".frame", el);
    let timer = null, ri = 0, fi = 0, cols = 0, rows = 0;
    for (const r of runs) {
      for (const f of r.frames) {
        const fr = data.frames[f.run] || [];
        rows = Math.max(rows, fr.length);
        for (const row of fr) cols = Math.max(cols, row.reduce((n, [t]) => n + cells(t), 0));
      }
    }
    const show = () => {   // the text first: a phone fits the plane above it
      if (sayEl) sayEl.innerHTML = runSayHtml(runs[ri], fi);
      if (cmdEl) cmdEl.textContent = withSim(cmd, runs[ri].scenario);
      disp.claim("run", runs[ri].frames[fi].run, true);
    };
    const tick = () => {
      show();
      if (fi < runs[ri].frames.length - 1) {
        fi++;
        timer = setTimeout(tick, RUN_STEP);
        return;
      }
      timer = setTimeout(() => { ri = (ri + 1) % runs.length; fi = 0; tick(); }, RUN_HOLD);
    };
    return {
      start() {
        clearTimeout(timer);
        if (!runs.length) return;
        frame.style.minWidth = `${cols}ch`;
        frame.style.minHeight = `calc(${rows} * 1.22em)`;   // .plane's line height
        ri = reduceMotion ? runs.length - 1 : 0;
        fi = reduceMotion ? runs[ri].frames.length - 1 : 0;
        if (reduceMotion) show();
        else tick();
      },
      stop() {
        clearTimeout(timer);
        timer = null;
        frame.style.minWidth = frame.style.minHeight = "";
        if (cmdEl) cmdEl.textContent = cmd;
      },
    };
  }

  /** The section across the reading line (mid-screen; near the bottom on a
      phone, where its text sits pinned under the lead plane), or null outside
      the strip. */
  function currentSection(secs) {
    const line = innerHeight * (isSmall() ? 0.9 : 0.52);
    return secs.find((s) => {
      const r = s.getBoundingClientRect();
      return r.top <= line && r.bottom > line;
    }) || null;
  }

  /** The room on a phone for view `name`'s plane, in viewport px: from the nav's
      foot to the top of the section's text, pinned at the screen's foot (CSS:
      sticky, `bottom` from the foot). */
  function phoneRoom(name) {
    const nav = $(".nav"), text = $(`#view-${name} .vsec-text`);
    const top = nav ? nav.getBoundingClientRect().bottom : 0;
    if (!text) return { top, bottom: innerHeight };
    const foot = parseFloat(getComputedStyle(text).bottom) || 0;
    return { top, bottom: innerHeight - foot - text.offsetHeight };
  }

  /** The view strip: as its sections pass the reading line, the planes follow
      (scene.lead), each section showing data.views' finished frames (the run
      section plays data.runs instead). */
  function initViewStrip(data, scene, disp) {
    const secs = $$("#views .vsec");
    const ex = data.examples.find((e) => e.id === data.views);
    if (!secs.length || !ex) return;
    const done = ex.steps[ex.steps.length - 1];
    const runs = runLoop(data, disp, scene.planes.run, $("#view-run .say"), $("#view-run .cmd"));
    const strip = $("#views");
    let active = null, queued = false;
    const focus = (name) => {
      const was = active;
      active = name;
      secs.forEach((s) => s.classList.toggle("current", s.dataset.view === name));
      strip.classList.toggle("on", name !== null);
      if (was === null && name !== null) PLANES.forEach((n) => disp.claim(n, done[n]));
      if (was === "run") runs.stop();
      if (name === null) PLANES.forEach((n) => disp.release(n));
      else if (name === "run") runs.start();
      else if (was === "run") disp.claim("run", done.run, true);
      scene.lead(name);
    };
    const check = () => {
      queued = false;
      const sec = currentSection(secs);
      const name = sec ? sec.dataset.view : null;
      if (name !== active) focus(name);
    };
    const queue = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(check);
    };
    addEventListener("scroll", queue, { passive: true });
    addEventListener("resize", queue);
    document.addEventListener("visibilitychange", () => {
      if (active !== "run") return;
      if (document.hidden) runs.stop();
      else runs.start();
    });
    motionListeners.push(() => { if (active === "run") runs.start(); });
    check();
  }

  // ------------------------------------------------------------------ tabs

  /** ARIA tabs with a roving tabindex: click, ArrowLeft/Right (wrapping), Home
      and End select a tab and call onSelect(tab). mark(tab) only shows a tab as
      selected (for a selection made in code). */
  function initTabs(tablist, onSelect) {
    const tabs = () => $$("[role=tab]", tablist);
    const mark = (tab) => {
      tabs().forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
      });
    };
    const choose = (tab, focus) => {
      mark(tab);
      if (focus) tab.focus();
      onSelect(tab);
    };
    tablist.addEventListener("click", (e) => {
      const tab = e.target.closest("[role=tab]");
      if (tab && tablist.contains(tab)) choose(tab, false);
    });
    tablist.addEventListener("keydown", (e) => {
      const list = tabs();
      const i = list.indexOf(e.target);
      if (i < 0) return;
      const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: list.length - 1 }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      choose(list[(to + list.length) % list.length], true);
    });
    return { mark };
  }

  // ------------------------------------------------------------------ player

  function player(data, disp) {
    const code = $("#code");
    const tablist = $("#tabs");
    const playBtn = $("#play");
    const status = { lint: $("#st-lint"), count: $("#st-count"), line: $("#st-line") };
    const st = { ex: 0, line: 0, col: 0, playing: !reduceMotion, timer: null };
    const highlighted = data.examples.map(() => []);   // per example, per line: highlight() output
    let rowsShown = 0;                                 // finished rows in #code
    let nowRow = null;                                 // the row being typed

    tablist.innerHTML = data.examples.map((e, i) =>
      `<button type="button" role="tab" id="ex-tab-${i}" data-i="${i}" aria-controls="code" ` +
      `aria-selected="false" tabindex="-1">${esc(e.file)}</button>`).join("");
    const tabs = initTabs(tablist, (tab) => select(Number(tab.dataset.i)));

    const ex = () => data.examples[st.ex];
    const lineHtml = (i) => {
      const cache = highlighted[st.ex];
      if (cache[i] === undefined) cache[i] = highlight(ex().lines[i]);
      return cache[i];
    };

    function applyStep(lineIdx) {
      let s = null;
      for (const step of ex().steps) if (step.line <= lineIdx) s = step;
      if (!s) return;
      PLANES.forEach((name) => disp.hero(name, s[name]));
      status.lint.textContent = `lint: ${s.lint}`;
      status.lint.className = s.lint === "OK" ? "ok" : "bad";
      status.count.textContent = `${s.nodes} nodes · ${s.edges} edges`;
    }

    // #code holds one .row per line, "\n" between rows. A finished row is
    // highlighted once and appended; only the row being typed is redrawn.
    function addRow(i, parent) {
      const row = document.createElement("span");
      row.className = "row";
      if (i > 0) parent.append("\n");
      parent.append(row);
      return row;
    }

    function fillRow(row, i, html) {
      row.innerHTML = `<span class="ln">${i + 1}</span>${html}`;
    }

    function clearCode() {
      code.textContent = "";
      code.setAttribute("aria-labelledby", `ex-tab-${st.ex}`);
      rowsShown = 0;
      nowRow = null;
    }

    function render() {
      const lines = ex().lines;
      const done = Math.min(st.line, lines.length);
      const before = rowsShown + (nowRow ? 1 : 0);
      if (nowRow && rowsShown < done) {               // the typed row is finished
        nowRow.classList.remove("now");
        fillRow(nowRow, rowsShown, lineHtml(rowsShown));
        nowRow = null;
        rowsShown++;
      }
      if (rowsShown < done) {
        const frag = document.createDocumentFragment();
        for (; rowsShown < done; rowsShown++) fillRow(addRow(rowsShown, frag), rowsShown, lineHtml(rowsShown));
        code.append(frag);
      }
      if (st.line < lines.length) {
        if (!nowRow) {
          nowRow = addRow(st.line, code);
          nowRow.classList.add("now");
        }
        fillRow(nowRow, st.line, highlight(lines[st.line].slice(0, st.col)) + '<span class="caret"></span>');
      }
      if (rowsShown + (nowRow ? 1 : 0) > before) {     // a row was added
        code.scrollTop = code.scrollHeight;
        status.line.textContent = `${ex().file} · line ${Math.min(st.line + 1, lines.length)}/${lines.length}`;
      }
    }

    function select(i, play = st.playing) {
      clearTimeout(st.timer);
      st.ex = i;
      st.line = 0;
      st.col = 0;
      tabs.mark(tablist.children[i]);
      clearCode();
      if (!play) {
        finish(false);
        return;
      }
      render();
      schedule(400);
    }

    function finish(advance = true) {
      clearTimeout(st.timer);
      st.line = ex().lines.length;
      render();
      applyStep(st.line - 1);
      if (advance && st.playing) st.timer = setTimeout(next, 6000);
    }

    const next = () => select((st.ex + 1) % data.examples.length);

    function schedule(ms) {
      clearTimeout(st.timer);
      if (st.playing) st.timer = setTimeout(tick, ms);
    }

    function tick() {
      const lines = ex().lines;
      if (st.line >= lines.length) {
        finish();
        return;
      }
      const line = lines[st.line];
      if (st.col < line.length) {
        // A space is typed together with the character after it, so indents and
        // gaps go by at half the keystrokes; a short pause after whitespace.
        st.col += line[st.col] === " " ? 2 : 1;
        render();
        const ch = line[st.col - 1] || "";
        schedule(/\s/.test(ch) ? 18 : 30 + Math.random() * 40);
        return;
      }
      applyStep(st.line);
      st.line++;
      st.col = 0;
      render();
      if (st.line >= lines.length) {
        finish();
        return;
      }
      schedule(line.trim() ? 380 : 140);
    }

    function setPlaying(on) {
      st.playing = on;
      playBtn.textContent = on ? "pause" : "play";
      playBtn.title = on ? "Pause typing" : "Resume typing";
    }

    playBtn.addEventListener("click", () => {
      setPlaying(!st.playing);
      if (!st.playing) clearTimeout(st.timer);
      else if (st.line >= ex().lines.length) next();
      else schedule(100);
    });
    $("#skip").addEventListener("click", () => finish());
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) clearTimeout(st.timer);
      else if (st.playing) schedule(300);
    });
    motionListeners.push((reduce) => {
      if (!reduce || !st.playing) return;
      setPlaying(false);
      finish(false);
    });
    setPlaying(st.playing);
    select(0);
  }

  // ------------------------------------------------------------------ playground
  // The repo's own Python (copied byte for byte into py/ by build_site.py) run by
  // Pyodide: playground.py asks the sigil package for a drawing (viewer, linter, simulator)
  // packed the way frames.json is packed, and the checker for the design's findings.
  // Nothing about the notation is decided here.

  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/";
  const SHARE = "play=";
  const CHECK_WAIT = 450;          // ms of quiet typing before a check (a draw waits 180)
  const CHECK_BUDGET = 1500;       // ms a check may take before checking waits for the button
  const VIEW_KEYS = "1 2 3 4 t";     // the drawing's view keys, as the terminal viewer's

  // Run speeds in frames a second: the terminal viewer's - / + steps. A run starts
  // at a readable 2/s; a viewer's own choice is remembered (index into the steps).
  const SIM_SPEEDS = [0.25, 0.5, 1, 2, 4, 8, 16, 32];
  const SIM_SPEED = 3;
  const SPEED_KEY = "sigil-pg-speed";
  const speedLabel = (fps) => `${{ 0.25: "¼", 0.5: "½" }[fps] ?? fps}/s`;
  function speedIndex(saved) {
    const i = saved ? Number(saved) : NaN;
    return Number.isInteger(i) && i >= 0 && i < SIM_SPEEDS.length ? i : SIM_SPEED;
  }

  // The findings panel's list items: `sigil check`'s findings, then the acknowledged
  // ones (dimmed, with their reason). data-line is the line a click selects.
  function findingsHtml(findings, accepted) {
    const item = (f, cls, tail) =>
      `<li class="${esc(cls)}"><button type="button" data-line="${Number(f.line)}">` +
      `${esc(cls)}:${Number(f.line)}:${esc(f.rule)}</button> ${esc(f.name)}: ${esc(tail)}` +
      (f.why ? `<span class="pg-why">${esc(f.why)}</span>` : "") + "</li>";
    return findings.map((f) => item(f, f.severity, f.message)).join("") +
      accepted.map((f) => item(f, "accepted", f.acknowledged || "")).join("");
  }

  // A run's story under the drawing, worded by the viewer (sim narration) as the
  // terminal viewer's rows under its footer: `path` and the episode's hops so
  // far by branch (the viewer's styled rows, the hop now bold, drawn by
  // `rowsHtml`; without them the text), the STORY_ROWS beats before this one
  // (dim), then this one after `›` — the narration line. Mono reads them all;
  // the classes only rank them.
  const STORY_ROWS = 2;
  function storyHtml(r, rowsHtml) {
    const told = r.story || [];
    const rows = r.path && rowsHtml ? [rowsHtml(r.path, (r.clusters || {}).path)]
      : [`<span class="pg-dim">path   </span>${esc(r.trail || "")}`];
    rows.push(...told.slice(-STORY_ROWS - 1, -1).map((b) => `<span class="pg-dim">  ${esc(b)}</span>`));
    rows.push(`<span class="pg-now">› ${esc(r.say || "")}</span>`);
    return rows.join("\n");
  }

  // The run's narration for a screen reader: #pg-say, a polite live region,
  // says the latest line at most once every SAY_GAP ms (a run at 32/s would
  // flood it otherwise); the line a run stops on is always said, late if need be.
  const SAY_GAP = 1500;
  function liveSayer(el, gap = SAY_GAP) {
    let last = -Infinity, timer = null, want = "";
    const flush = () => {
      timer = null;
      last = Date.now();
      if (el.textContent !== want) el.textContent = want;
    };
    return (text) => {
      want = text;
      if (timer) return;
      const wait = last + gap - Date.now();
      if (wait <= 0) flush();
      else timer = setTimeout(flush, wait);
    };
  }

  const b64url = {
    encode(text) {
      let bin = "";
      for (const b of new TextEncoder().encode(text)) bin += String.fromCharCode(b);
      return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    },
    decode(s) {
      const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
      return new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
    },
  };

  function sharedText() {
    const h = location.hash.slice(1);
    if (!h.startsWith(SHARE)) return null;
    try { return b64url.decode(h.slice(SHARE.length)); } catch { return null; }
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const el = document.createElement("script");
      el.src = src;
      el.onload = resolve;
      el.onerror = () => reject(new Error(`could not load ${src}`));
      document.head.append(el);
    });
  }

  function initPlayground(examples) {
    const root = $("#pg");
    if (!root) return;
    const el = {
      go: $("#pg-go"), msg: $("#pg-msg"), app: $("#pg-app"), example: $("#pg-example"),
      views: [...document.querySelectorAll("#pg-views button[data-view]")], share: $("#pg-share"),
      src: $("#pg-src"), hl: $("#pg-hl"), draw: $("#pg-draw"), legend: $("#pg-legend"),
      story: $("#pg-story"), say: $("#pg-say"),
      scenario: $("#pg-scenario"), back: $("#pg-back"), play: $("#pg-play"), fwd: $("#pg-fwd"),
      scrub: $("#pg-scrub"), tick: $("#pg-tick"), speed: $("#pg-speed"), lint: $("#pg-lint"),
      count: $("#pg-count"), diags: $("#pg-diags"), log: $("#pg-log"), check: $("#pg-check"),
      findings: $("#pg-findings"), mode: $("#pg-mode"), recheck: $("#pg-recheck"),
    };
    const st = { view: "flow", scenario: "", frame: 0, last: 0, beats: [], playing: false,
      speed: speedIndex(store.get(SPEED_KEY)),
      timer: null, typing: null, styles: 0, api: null, booting: false,
      checkTimer: null, checked: "", checkPaused: false };

    const sayLive = liveSayer(el.say);

    el.speed.innerHTML = SIM_SPEEDS.map((fps, i) =>
      `<option value="${i}">${speedLabel(fps)}</option>`).join("");
    el.speed.value = String(st.speed);

    el.example.innerHTML = examples.map((e, i) =>
      `<option value="${i}">${esc(e.file)}</option>`).join("");

    // frame styles: ids are stable for the session; add the ones not seen yet
    const sheet = document.createElement("style");
    document.head.append(sheet);
    function addStyles(table) {
      let css = "";
      for (; st.styles < table.length; st.styles++) {
        const [fg, bg, bold] = table[st.styles];
        const parts = [];
        const fgCss = roleCss(fg), bgCss = roleCss(bg);
        if (fgCss) parts.push(`color:${fgCss}`);
        if (bgCss) parts.push(`background:${bgCss}`);
        if (bold) parts.push("font-weight:700");
        if (parts.length) css += `.p${st.styles}{${parts.join(";")}}\n`;
      }
      if (css) sheet.append(css);
    }
    const rowsHtml = (rows, tables) => rows.map((row, y) => drawnRuns(row, tables && tables[y])
      .map(([text, sid]) => `<span class="p${Number(sid)}">${wrapFallback(esc(text))}</span>`)
      .join("")).join("\n");

    function say(text, bad = false) {
      el.msg.textContent = text;
      el.msg.classList.toggle("bad", bad);
    }

    async function boot() {
      if (st.booting || st.api) return;
      st.booting = true;
      el.go.disabled = true;
      root.dataset.state = "loading";
      try {
        say("loading Python (Pyodide)…");
        if (!window.loadPyodide) await loadScript(`${PYODIDE}pyodide.js`);
        const py = await window.loadPyodide({ indexURL: PYODIDE });
        say("loading sigil…");
        const res = await fetch("py/manifest.json");
        if (!res.ok) throw new Error(`py/manifest.json: HTTP ${res.status}`);
        const man = await res.json();
        py.FS.mkdirTree("/sigil/themes");
        // the package's files carry their folders (sigil/core/lex.py, …)
        for (const f of man.files) {
          const dir = f.slice(0, f.lastIndexOf("/") + 1);
          if (dir) py.FS.mkdirTree(`/sigil/${dir}`);
        }
        const get = async (url) => {
          const r = await fetch(url);
          if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
          return r.text();
        };
        await Promise.all([
          ...man.files.map(async (f) => py.FS.writeFile(`/sigil/${f}`, await get(`py/${f}`))),
          ...man.themes.map(async (f) => py.FS.writeFile(`/sigil/themes/${f}`, await get(`themes/${f}`))),
        ]);
        py.runPython("import sys; sys.path.insert(0, '/sigil')");
        st.api = py.pyimport("playground");
        root.dataset.state = "ready";
        el.app.hidden = false;
        say("");
        const shared = sharedText();
        setText(shared ?? examples[0]?.lines.join("\n") ?? "#!sketch\n[A] -> [B]\n");
        if (shared === null) el.example.value = "0";
        refresh();
      } catch (err) {
        console.error(err);
        root.dataset.state = "idle";
        el.go.disabled = false;
        say(`the playground could not start: ${err.message || err}`, true);
      } finally {
        st.booting = false;
      }
    }

    function call(fn, req) {
      try {
        return JSON.parse(st.api[fn](JSON.stringify(req)));
      } catch (err) {
        const text = String(err.message || err).trim().split("\n").pop();
        return { error: text };
      }
    }

    // the editor: a transparent textarea over its highlighted copy
    function paint() {
      el.hl.innerHTML = el.src.value.split("\n").map(highlight).join("\n") + "\n";
      syncScroll();
    }
    function syncScroll() {
      el.hl.scrollTop = el.src.scrollTop;
      el.hl.scrollLeft = el.src.scrollLeft;
    }
    function setText(text) {
      el.src.value = text.replace(/\n$/, "");
      paint();
    }

    function cols() {
      const probe = document.createElement("span");
      probe.textContent = "0".repeat(20);
      probe.style.visibility = "hidden";
      el.draw.append(probe);
      const ch = probe.getBoundingClientRect().width / 20 || 8;
      probe.remove();
      return Math.max(30, Math.floor((el.draw.clientWidth - 16) / ch));
    }

    const request = () => ({ text: el.src.value, view: st.view, width: cols() });

    function showDrawing(r) {
      addStyles(r.styles);
      const side = r.clusters || {};
      el.draw.innerHTML = rowsHtml(r.rows, side.rows);
      el.legend.innerHTML = rowsHtml(r.legend || [], side.legend);
    }

    // a fresh draw: lint, counts and the scenario list follow the text
    function refresh() {
      const r = call("draw", request());
      if (r.error) {
        el.lint.textContent = `python: ${r.error}`;
        el.lint.className = "bad";
        return;
      }
      showDrawing(r);
      const errs = r.lint.filter((d) => d.severity === "error").length;
      const warns = r.lint.filter((d) => d.severity === "warn").length;
      el.lint.textContent = `lint: ${errs || warns ? `${errs}E ${warns}W` : "OK"}`;
      el.lint.className = errs || warns ? "bad" : "ok";
      el.count.textContent = `${r.nodes} nodes · ${r.edges} edges`;
      el.diags.innerHTML = r.lint.map((d, i) =>
        `<li class="${esc(d.severity)}"><button type="button" data-i="${i}">` +
        `${esc(d.severity)}:${d.line}:${esc(d.rule)}</button> ${esc(d.message)}</li>`).join("");
      el.diags.onclick = (e) => {
        const b = e.target.closest("button[data-i]");
        if (b) goToLine(r.lint[Number(b.dataset.i)].line);
      };
      scheduleCheck();
      const keep = r.scenarios.some((s) => s.name === st.scenario) ? st.scenario : "";
      el.scenario.innerHTML = scenarioOptions(r.scenarios);
      el.scenario.value = keep;
      st.scenario = keep;
      if (keep) frame(0);
      else simOff();
    }

    // the findings panel: the checker at k = 1, after the drawing, within CHECK_BUDGET
    const checkRequest = () => ({ text: el.src.value, mode: el.mode.value || null });

    function scheduleCheck() {
      clearTimeout(st.checkTimer);
      if (JSON.stringify(checkRequest()) === st.checked) {
        el.findings.classList.remove("stale");     // back to the text last checked
        return;
      }
      if (st.checkPaused) {
        el.check.textContent = "check: waiting (press check)";
        el.check.className = "";
        return;
      }
      st.checkTimer = setTimeout(runCheck, CHECK_WAIT);
    }

    function runCheck() {
      clearTimeout(st.checkTimer);
      const req = checkRequest();
      const started = performance.now();
      const r = call("check", req);
      const ms = performance.now() - started;
      st.checked = JSON.stringify(req);
      st.checkPaused = ms > CHECK_BUDGET;          // too slow to run on every pause
      el.recheck.hidden = !st.checkPaused;
      showFindings(r, ms);
    }

    function showFindings(r, ms) {
      el.findings.classList.remove("stale");
      if (r.error) {
        el.check.textContent = `check: ${r.error}`;
        el.check.className = "bad";
        el.findings.innerHTML = "";
        return;
      }
      const n = (sev) => r.findings.filter((f) => f.severity === sev).length;
      const [errs, warns, infos] = [n("error"), n("warn"), n("info")];
      const counts = errs || warns || infos ? `${errs}E ${warns}W ${infos}i` : "OK";
      const extra = [r.hidden ? `${r.hidden} hidden` : "",
        r.acknowledged.length ? `${r.acknowledged.length} accepted` : ""].filter(Boolean);
      el.check.textContent = `check (${r.mode}, k=${r.k}): ${counts}` +
        (extra.length ? ` · ${extra.join(" · ")}` : "");
      el.check.className = errs || warns ? "bad" : "ok";
      el.check.title = `${Math.round(ms)} ms`;
      el.findings.innerHTML = findingsHtml(r.findings, r.acknowledged);
    }

    function goToLine(n) {
      const lines = el.src.value.split("\n");
      const k = Math.max(1, Math.min(n || 1, lines.length));
      const start = lines.slice(0, k - 1).reduce((a, l) => a + l.length + 1, 0);
      el.src.focus();
      el.src.setSelectionRange(start, start + lines[k - 1].length);
    }

    function simOff() {
      stop();
      st.frame = st.last = 0;
      el.scrub.max = "0";
      el.scrub.value = "0";
      el.tick.textContent = "";
      el.log.hidden = true;
      el.story.hidden = true;
      sayLive("");
      root.classList.remove("running");
      [el.back, el.play, el.fwd, el.scrub].forEach((b) => { b.disabled = true; });
      el.draw.setAttribute("aria-keyshortcuts", VIEW_KEYS);
    }

    function frame(k) {
      const r = call("sim", { ...request(), scenario: st.scenario, frame: k });
      if (r.error) {
        el.tick.textContent = r.error;
        stop();
        return;
      }
      showDrawing(r);
      root.classList.add("running");
      [el.back, el.play, el.fwd, el.scrub].forEach((b) => { b.disabled = false; });
      el.draw.setAttribute("aria-keyshortcuts", `${VIEW_KEYS} Space , . < > - +`);
      st.frame = r.frame;
      st.last = r.last;
      st.beats = r.beats || [];
      el.scrub.max = String(r.last);
      el.scrub.value = String(r.frame);
      el.tick.textContent = `t${r.tick}/${r.ticks}` + (r.outcome ? ` · ${r.outcome}` : "");
      el.story.hidden = false;
      el.story.innerHTML = storyHtml(r, rowsHtml);
      sayLive((r.say || "") + (r.outcome ? ` — ${r.outcome}` : ""));
      el.log.hidden = false;
      el.log.textContent = r.log.join("\n");
      el.log.scrollTop = el.log.scrollHeight;
      if (r.frame >= r.last) stop();
    }

    function stop() {
      clearInterval(st.timer);
      st.timer = null;
      st.playing = false;
      el.play.textContent = "play";
      el.play.title = "Play (space)";
    }
    function play() {
      if (!st.scenario) return;
      if (st.frame >= st.last) frame(0);
      st.playing = true;
      el.play.textContent = "pause";
      el.play.title = "Pause (space)";
      arm();
    }
    function arm() {
      clearInterval(st.timer);
      st.timer = setInterval(() => frame(st.frame + 1), 1000 / SIM_SPEEDS[st.speed]);
    }
    function step(delta) {
      if (!st.scenario) return;
      stop();
      frame(Math.max(0, Math.min(st.last, st.frame + delta)));
    }
    // < >: the previous / next frame where something happens (a beat)
    function stepEvent(dir) {
      if (!st.scenario) return;
      const to = dir > 0 ? st.beats.find((k) => k > st.frame)
        : st.beats.filter((k) => k < st.frame).pop();
      stop();
      frame(to ?? (dir > 0 ? st.last : 0));
    }
    function setSpeed(i) {
      st.speed = Math.max(0, Math.min(i, SIM_SPEEDS.length - 1));
      el.speed.value = String(st.speed);
      store.set(SPEED_KEY, String(st.speed));
      if (st.playing) arm();                       // keep playing, at the new pace
    }

    // the views in the terminal viewer's order: 1 2 3 4 pick one, t the next
    function setView(v) {
      st.view = v;
      el.views.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === v)));
      if (st.scenario) frame(st.frame);
      else refresh();
    }
    function viewKey(key) {
      const names = el.views.map((b) => b.dataset.view);
      const at = names.indexOf(st.view);
      return key === "t" ? names[(at + 1) % names.length] : names[Number(key) - 1];
    }

    el.go.addEventListener("click", boot);
    el.src.addEventListener("input", () => {
      paint();
      stop();
      el.findings.classList.add("stale");
      clearTimeout(st.typing);
      st.typing = setTimeout(refresh, 180);
    });
    el.findings.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-line]");
      if (b) goToLine(Number(b.dataset.line));
    });
    el.mode.addEventListener("change", runCheck);
    el.recheck.addEventListener("click", runCheck);
    el.src.addEventListener("scroll", syncScroll);
    el.src.addEventListener("keydown", (e) => {
      if (e.key === "Tab" && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();                        // Esc, then Tab, leaves the editor
        if (!document.execCommand("insertText", false, "  ")) {
          const { selectionStart: a, selectionEnd: b, value } = el.src;
          el.src.value = value.slice(0, a) + "  " + value.slice(b);
          el.src.selectionStart = el.src.selectionEnd = a + 2;
          el.src.dispatchEvent(new Event("input"));
        }
      } else if (e.key === "Escape") {
        el.src.blur();
      }
    });
    el.example.addEventListener("change", () => {
      const ex = examples[Number(el.example.value)];
      if (!ex) return;
      setText(ex.lines.join("\n"));
      st.scenario = "";
      refresh();
    });
    el.views.forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
    el.scenario.addEventListener("change", () => {
      st.scenario = el.scenario.value;
      stop();
      if (st.scenario) frame(0);
      else refresh();
    });
    el.play.addEventListener("click", () => (st.playing ? stop() : play()));
    el.back.addEventListener("click", () => step(-1));
    el.fwd.addEventListener("click", () => step(1));
    el.speed.addEventListener("change", () => setSpeed(Number(el.speed.value)));
    // the drawing takes the terminal viewer's run keys while a scenario is on
    // the drawing takes the viewer's view keys (1 2 3 4, t) at any time
    el.draw.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const v = /^[1-9t]$/.test(e.key) ? viewKey(e.key) : undefined;
      if (v) {
        e.preventDefault();
        setView(v);
        return;
      }
      if (!st.scenario) return;
      const act = { " ": () => (st.playing ? stop() : play()), ",": () => step(-1),
        ".": () => step(1), "<": () => stepEvent(-1), ">": () => stepEvent(1), "-": () => setSpeed(st.speed - 1), "+": () => setSpeed(st.speed + 1),
        "=": () => setSpeed(st.speed + 1) }[e.key];
      if (!act) return;
      e.preventDefault();
      act();
    });
    el.scrub.addEventListener("input", () => { stop(); frame(Number(el.scrub.value)); });
    el.share.addEventListener("click", async () => {
      const url = `${location.origin}${location.pathname}#${SHARE}${b64url.encode(el.src.value)}`;
      history.replaceState(null, "", url);
      let ok = true;
      try { await navigator.clipboard.writeText(url); } catch { ok = false; }
      el.share.textContent = ok ? "link copied" : "link in the address bar";
      setTimeout(() => { el.share.textContent = "share"; }, 1800);
    });
    // a run plays only when asked; reduced motion switched on mid-run pauses it
    motionListeners.push((reduce) => { if (reduce && st.playing) stop(); });
    let resizeTimer = null;
    addEventListener("resize", () => {
      if (!st.api) return;
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => (st.scenario ? frame(st.frame) : refresh()), 200);
    });
    simOff();
    if (sharedText() !== null) {
      $("#playground").scrollIntoView();
      boot();
    }
  }

  // ------------------------------------------------------------------ brand
  // The name unpacks on hover / focus: each glyph's letter grows into its word
  // (Sigil → Symbolic Intent Glyph Intermediate Language, see language.md "On
  // the name"). New letters arrive as scrambled glyph characters and settle left
  // to right; leaving runs the same timeline backwards from wherever it is.

  const SCRAMBLE = "[]{}<>()|~*&?!$@#=:/\\";
  const BRAND_STEP = 16;          // ms between successive letters starting
  const BRAND_SETTLE = 170;       // ms a letter scrambles before it settles

  function initBrand() {
    const link = $(".brand");
    const text = $(".brand-text", link);
    const words = (link.dataset.expand || "").split(/\s+/);
    // The compact name: (open, letter, close, kind) per glyph, read from the markup.
    const glyphs = [];
    const kids = [...text.childNodes];
    for (let i = 0; i + 2 < kids.length; i += 3) {
      glyphs.push({ open: kids[i].textContent, letter: kids[i + 1].textContent,
        close: kids[i + 2].textContent, kind: kids[i].className });
    }
    if (glyphs.length !== words.length) return;   // markup and words disagree: keep it static
    let tails = 0;                                  // letters added across all words so far
    glyphs.forEach((g, i) => { g.tail = words[i].slice(1); g.first = tails; tails += g.tail.length; });
    const total = tails * BRAND_STEP + BRAND_SETTLE;

    function render(t) {
      let html = "";
      for (const g of glyphs) {
        html += `<span class="${g.kind}">${esc(g.open)}</span><span class="brand-initial">${esc(g.letter)}</span>`;
        for (let j = 0; j < g.tail.length; j++) {
          const start = (g.first + j) * BRAND_STEP;
          if (t < start) break;
          html += t < start + BRAND_SETTLE
            ? `<span class="brand-scramble ${g.kind}">${esc(SCRAMBLE[Math.floor(Math.random() * SCRAMBLE.length)])}</span>`
            : esc(g.tail[j]);
        }
        html += `<span class="${g.kind}">${esc(g.close)}</span>`;
      }
      text.innerHTML = html;
    }

    let t = 0, target = 0, last = 0, raf = 0;
    function tick(now) {
      const dt = last ? now - last : 16;
      last = now;
      t = target > t ? Math.min(target, t + dt) : Math.max(target, t - dt * 1.6);
      render(t);
      link.classList.toggle("open", t > 0);
      raf = t === target ? 0 : requestAnimationFrame(tick);
    }
    function go(open) {
      target = open ? total : 0;
      if (reduceMotion) {
        t = target;
        render(t);
        link.classList.toggle("open", open);
        return;
      }
      if (!raf) {
        last = 0;
        raf = requestAnimationFrame(tick);
      }
    }
    link.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") go(true); });
    link.addEventListener("pointerleave", () => go(false));
    link.addEventListener("focus", () => { if (link.matches(":focus-visible")) go(true); });
    link.addEventListener("blur", () => go(false));
  }

  // ------------------------------------------------------------------ page bits

  function initFocus() {
    const btn = $("#focus");
    btn.addEventListener("click", () => {
      const on = document.body.classList.toggle("focused");
      btn.setAttribute("aria-pressed", String(on));
    });
  }

  function selectText(node) {
    const range = document.createRange();
    range.selectNodeContents(node);
    const sel = getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function initInstall() {
    const root = $(".install");
    if (!root) return;
    initTabs($("[role=tablist]", root), (tab) => {
      const pane = tab.getAttribute("aria-controls");
      $$("[role=tabpanel]", root).forEach((p) => { p.hidden = p.id !== pane; });
    });
    $$("pre.copy").forEach((pre) => {
      pre.dataset.copy = pre.textContent.trim();
      const text = pre.firstChild;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-btn";
      btn.textContent = "copy";
      let timer = null;
      btn.addEventListener("click", async () => {
        clearTimeout(timer);
        try {
          await navigator.clipboard.writeText(pre.dataset.copy);
          btn.textContent = "copied";
        } catch {
          selectText(text);                            // no clipboard access: ready for ctrl+c
          btn.textContent = "selected";
        }
        timer = setTimeout(() => { btn.textContent = "copy"; }, 1400);
      });
      pre.appendChild(btn);
    });
  }

  function initSnippets() {
    $$("code.hl").forEach((el) => { el.innerHTML = highlight(el.textContent); });
    $$("pre.hl-block").forEach((el) => {
      el.innerHTML = el.textContent.split("\n").map(highlight).join("\n");
    });
  }

  async function loadFrames() {
    const res = await fetch("frames.json");
    if (!res.ok) throw new Error(`frames.json: HTTP ${res.status}`);
    const data = await res.json();
    if (!Array.isArray(data.styles) || !Array.isArray(data.frames) ||
        !Array.isArray(data.examples) || !data.examples.length) {
      throw new Error("frames.json: no examples");
    }
    return data;
  }

  /** No frames: say so in the editor, hide the viewer planes, disable the controls. */
  function editorUnavailable(planes, err) {
    console.warn("frames.json unavailable", err);
    Object.values(planes).forEach((el) => { el.hidden = true; });
    $$("#play, #skip").forEach((b) => { b.disabled = true; });
    $("#tabs").textContent = "";
    $("#code").textContent = "The examples could not be loaded.";
    $$(".editor-status span").forEach((el) => { el.textContent = ""; });
  }

  async function main() {
    drawLogo();
    initBrand();
    initSnippets();
    initFocus();
    initInstall();
    initThemes();
    const scene = buildScene(phoneRoom);
    let examples = [];
    try {
      const data = await loadFrames();
      examples = data.examples;
      installFrameStyles(data.styles);
      const disp = frameDisplay(data, scene.planes, scene.refit);
      player(data, disp);
      initViewStrip(data, scene, disp);
    } catch (err) {
      editorUnavailable(scene.planes, err);
    }
    initPlayground(examples);
  }

  main();
})();
