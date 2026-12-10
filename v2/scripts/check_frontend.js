#!/usr/bin/env node
// Zero-dependency ES module undefined-identifier checker (no-undef) for v2/frontend/js.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FRONTEND_JS_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "frontend", "js");
const KW = new Set([
  "await", "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete",
  "do", "else", "enum", "export", "extends", "false", "finally", "for", "function", "if", "import",
  "in", "instanceof", "let", "new", "null", "of", "return", "static", "super", "switch", "this",
  "throw", "true", "try", "typeof", "undefined", "var", "void", "while", "with", "yield", "async",
  "from", "as", "get", "set", "target", "meta", "arguments",
]);
const GLOBALS = new Set([
  "window", "document", "console", "fetch", "URL", "URLSearchParams", "FormData", "Headers", "Request",
  "Response", "AbortController", "Event", "CustomEvent", "Promise", "Map", "Set", "WeakMap", "WeakSet",
  "Array", "Object", "String", "Number", "Boolean", "Date", "Math", "JSON", "RegExp", "Error",
  "TypeError", "RangeError", "SyntaxError", "parseInt", "parseFloat", "isNaN", "isFinite",
  "encodeURIComponent", "decodeURIComponent", "setTimeout", "clearTimeout", "setInterval",
  "clearInterval", "NaN", "Infinity", "undefined", "globalThis", "HTMLElement", "Node", "Element", "Intl",
  "alert", "confirm", "location", "history", "navigator", "localStorage", "sessionStorage",
]);

function tokenize(src) {
  const tokens = [];
  let line = 1;
  const braceStack = [];
  const regexBefore = new Set(["=", "(", "[", ",", ":", "?", "!", "~", "+", "-", "*", "/", "%", "&", "|", "^", "<", ">", "=>", "{", ";"]);
  const scanBacktick = (i) => {
    for (; i < src.length;) {
      if (src[i] === "\\") { if (src[i + 1] === "\n") line += 1; i += 2; continue; }
      if (src[i] === "`") { tokens.push({ type: "str", val: "`", line }); return i + 1; }
      if (src[i] === "$" && src[i + 1] === "{") {
        tokens.push({ type: "str", val: "`", line }); tokens.push({ type: "punct", val: "${", line });
        braceStack.push("tmpl"); return i + 2;
      }
      if (src[i] === "\n") line += 1;
      i += 1;
    }
    return i;
  };
  for (let i = 0; i < src.length;) {
    const ch = src[i];
    if (ch === "\n") { line += 1; i += 1; continue; }
    if (" \t\r".includes(ch)) { i += 1; continue; }
    if (ch === "/" && src[i + 1] === "/") { while (i < src.length && src[i] !== "\n") i += 1; continue; }
    if (ch === "/" && src[i + 1] === "*") {
      i += 2;
      while (i < src.length && !(src[i] === "*" && src[i + 1] === "/")) { if (src[i] === "\n") line += 1; i += 1; }
      i += 2; continue;
    }
    if (ch === "`") { i = scanBacktick(i + 1); continue; }
    if (ch === "'" || ch === '"') {
      const q = ch; i += 1;
      while (i < src.length && src[i] !== q) {
        if (src[i] === "\\") { if (src[i + 1] === "\n") line += 1; i += 2; continue; }
        if (src[i] === "\n") line += 1;
        i += 1;
      }
      if (src[i] === q) i += 1;
      tokens.push({ type: "str", val: q, line }); continue;
    }
    if (ch === "{") { braceStack.push("brace"); tokens.push({ type: "punct", val: "{", line }); i += 1; continue; }
    if (ch === "}") {
      tokens.push({ type: "punct", val: "}", line }); i += 1;
      if (braceStack.pop() === "tmpl") i = scanBacktick(i);
      continue;
    }
    const prev = tokens[tokens.length - 1];
    if (ch === "/" && (!prev || (prev.type === "punct" && regexBefore.has(prev.val)) || (prev.type === "id" && ["return", "throw", "case", "else"].includes(prev.val)))) {
      i += 1;
      for (let inCls = false; i < src.length && src[i] !== "\n"; i += 1) {
        if (src[i] === "\\") { i += 1; continue; }
        if (src[i] === "[") inCls = true;
        else if (src[i] === "]") inCls = false;
        else if (src[i] === "/" && !inCls) { i += 1; while (/[A-Za-z]/.test(src[i] || "")) i += 1; break; }
      }
      tokens.push({ type: "num", val: "/r/", line }); continue;
    }
    if (/[A-Za-z_$]/.test(ch)) {
      let val = ""; while (i < src.length && /[A-Za-z0-9_$]/.test(src[i])) val += src[i++];
      tokens.push({ type: "id", val, line }); continue;
    }
    if (/[0-9]/.test(ch)) {
      while (i < src.length && /[0-9A-Za-z_.]/.test(src[i])) i += 1;
      tokens.push({ type: "num", val: "0", line }); continue;
    }
    const two = src.slice(i, i + 2);
    if (["=>", "?.", "==", "!=", "<=", ">=", "&&", "||", "??", "++", "--", "+=", "-="].includes(two)) {
      tokens.push({ type: "punct", val: two, line }); i += 2; continue;
    }
    tokens.push({ type: "punct", val: ch, line }); i += 1;
  }
  return tokens;
}

function matchEnd(toks, startIdx, openVal, closeVal) {
  let d = 0;
  const isBrace = openVal === "{" || openVal === "${";
  for (let i = startIdx; i < toks.length; i += 1) {
    const v = toks[i].val;
    if (isBrace ? (v === "{" || v === "${") : v === openVal) d += 1;
    else if (v === closeVal) { d -= 1; if (d === 0) return i; }
  }
  return toks.length - 1;
}

function extractPatNames(toks, start, end, skipSet) {
  const names = [];
  let depth = 0, inDefault = false;
  for (let k = start; k <= end; k += 1) {
    const x = toks[k];
    if (x.val === "(" || x.val === "[" || x.val === "{") depth += 1;
    else if (x.val === ")" || x.val === "]" || x.val === "}") depth -= 1;
    else if (depth === 0 && x.val === "=") inDefault = true;
    else if (depth === 0 && x.val === ",") inDefault = false;
    else if (inDefault) continue;
    else if (x.type === "id" && !KW.has(x.val)) {
      if (toks[k + 1]?.val === ":") { skipSet.add(k); continue; }
      if (toks[k - 1]?.val === "." || toks[k - 1]?.val === "?.") continue;
      names.push(x.val);
      skipSet.add(k);
    }
  }
  return names;
}

function checkFile(filePath, src) {
  const toks = tokenize(src);
  const skipIdx = new Set();
  const bodyDecls = new Map(); // token index -> string[]
  const exprBodyRanges = []; // { start, end, names }
  const hoisted = new Set(GLOBALS);

  for (let i = 0; i < toks.length; i += 1) {
    const t = toks[i], prev = toks[i - 1], next = toks[i + 1];
    if (t.type === "id" && t.val === "function") {
      let j = i + 1;
      if (toks[j]?.val === "*") j += 1;
      let fnName = null;
      if (toks[j]?.type === "id") { fnName = toks[j].val; hoisted.add(fnName); skipIdx.add(j); j += 1; }
      if (toks[j]?.val === "(") {
        const pEnd = matchEnd(toks, j, "(", ")");
        const names = extractPatNames(toks, j + 1, pEnd - 1, skipIdx);
        if (fnName) names.push(fnName);
        if (toks[pEnd + 1]?.val === "{") bodyDecls.set(pEnd + 1, names);
      }
    } else if (t.type === "id" && t.val === "class") {
      if (next?.type === "id" && next.val !== "extends") { hoisted.add(next.val); skipIdx.add(i + 1); }
    } else if (t.type === "id" && t.val === "catch" && next?.val === "(") {
      const pEnd = matchEnd(toks, i + 1, "(", ")");
      const names = extractPatNames(toks, i + 2, pEnd - 1, skipIdx);
      if (toks[pEnd + 1]?.val === "{") bodyDecls.set(pEnd + 1, names);
    } else if (t.val === "(") {
      const pEnd = matchEnd(toks, i, "(", ")");
      if (toks[pEnd + 1]?.val === "=>") {
        const names = extractPatNames(toks, i + 1, pEnd - 1, skipIdx);
        if (toks[pEnd + 2]?.val === "{") bodyDecls.set(pEnd + 2, names);
        else exprBodyRanges.push({ start: pEnd + 2, names });
      } else if (prev?.type === "id" && !KW.has(prev.val) && toks[pEnd + 1]?.val === "{") {
        const bPrev = toks[i - 2];
        if (bPrev?.val !== "." && bPrev?.val !== "function") {
          skipIdx.add(i - 1); // class method / object shorthand method name
          bodyDecls.set(pEnd + 1, extractPatNames(toks, i + 1, pEnd - 1, skipIdx));
        }
      }
    } else if (t.type === "id" && next?.val === "=>" && !KW.has(t.val)) {
      skipIdx.add(i);
      if (toks[i + 2]?.val === "{") bodyDecls.set(i + 2, [t.val]);
      else exprBodyRanges.push({ start: i + 2, names: [t.val] });
    }
  }

  const scopes = [{ end: toks.length, decls: hoisted }];
  const refs = [];
  for (let i = 0; i < toks.length; i += 1) {
    while (scopes.length > 1 && i > scopes[scopes.length - 1].end) scopes.pop();
    const t = toks[i], prev = toks[i - 1], next = toks[i + 1];
    const exprArrow = exprBodyRanges.find((e) => e.start === i);
    if (exprArrow) {
      let end = i, dP = 0, dB = 0, dC = 0;
      for (; end < toks.length; end += 1) {
        const v = toks[end].val;
        if (v === "(") dP += 1; else if (v === ")") { if (dP === 0) break; dP -= 1; }
        else if (v === "[") dB += 1; else if (v === "]") { if (dB === 0) break; dB -= 1; }
        else if (v === "{" || v === "${") dC += 1; else if (v === "}") { if (dC === 0) break; dC -= 1; }
        else if (dP === 0 && dB === 0 && dC === 0 && (v === "," || v === ";")) break;
      }
      scopes.push({ end: end - 1, decls: new Set(exprArrow.names) });
    }
    if (t.val === "{" || t.val === "${") {
      scopes.push({ end: matchEnd(toks, i, t.val, "}"), decls: new Set(bodyDecls.get(i) || []) });
      continue;
    }
    if (t.type !== "id") continue;
    if (t.val === "import" && next?.val !== "(") {
      for (let j = i + 1; j < toks.length && toks[j].val !== ";"; j += 1) {
        if (toks[j].val === "from") { skipIdx.add(j); skipIdx.add(j + 1); break; }
        if (toks[j].type === "id" && toks[j].val !== "as" && toks[j + 1]?.val !== "as") scopes[0].decls.add(toks[j].val);
        skipIdx.add(j);
      }
      continue;
    }
    if ((t.val === "const" || t.val === "let" || t.val === "var") && next) {
      const targetScope = t.val === "var" ? scopes[0] : scopes[scopes.length - 1];
      let j = i + 1, depth = 0, inInit = false;
      for (; j < toks.length; j += 1) {
        const x = toks[j];
        if (depth === 0 && (x.val === ";" || ((x.val === "in" || x.val === "of") && !inInit))) break;
        if (x.val === "{" || x.val === "[" || x.val === "(") depth += 1;
        else if (x.val === "}" || x.val === "]" || x.val === ")") depth -= 1;
        else if (depth === 0 && x.val === "=") inInit = true;
        else if (depth === 0 && x.val === ",") inInit = false;
        else if (!inInit && x.type === "id" && toks[j + 1]?.val !== ":") { targetScope.decls.add(x.val); skipIdx.add(j); }
        else if (depth > 0 && !inInit && x.type === "id" && toks[j + 1]?.val === ":") skipIdx.add(j);
      }
      continue;
    }
    if (skipIdx.has(i) || KW.has(t.val)) continue;
    if (prev?.val === "." || prev?.val === "?.") continue;
    if (next?.val === ":" && (!prev || ["{", ",", "async"].includes(prev.val))) continue;
    if (next?.val === "as" || prev?.val === "as") continue;
    refs.push({ name: t.val, line: t.line, visible: scopes.some((s) => s.decls.has(t.val)) });
  }
  return refs.filter((r) => !r.visible).map((r) => ({ file: filePath, line: r.line, name: r.name }));
}

const files = [];
const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); e.isDirectory() ? walk(p) : e.name.endsWith(".js") && files.push(p); } };
walk(FRONTEND_JS_DIR);
const errors = files.sort().flatMap((f) => checkFile(path.relative(path.resolve(FRONTEND_JS_DIR, "..", ".."), f), fs.readFileSync(f, "utf8")));
for (const e of errors) console.error(`${e.file}:${e.line}: '${e.name}' is not defined (no-undef)`);
if (errors.length) { console.error(`Found ${errors.length} undefined identifier(s).`); process.exit(1); }
console.log(`Frontend static check passed (${files.length} files, 0 undefined identifiers).`);
