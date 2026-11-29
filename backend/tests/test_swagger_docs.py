"""Tests verifying custom Swagger UI /docs schema-driven request body forms."""

import json
import re
import shutil
import subprocess
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest

from app.main import app


def _resolve_ref(ref: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    parts = ref.lstrip("#/").split("/")
    node: Any = spec
    for part in parts:
        node = node[part]
    return dict(node)


def _extract_object_variants(schema: Dict[str, Any], spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    if "$ref" in schema:
        return _extract_object_variants(_resolve_ref(schema["$ref"], spec), spec)
    branches = schema.get("anyOf") or schema.get("oneOf")
    if branches:
        variants: List[Dict[str, Any]] = []
        for branch in branches:
            resolved = _resolve_ref(branch["$ref"], spec) if "$ref" in branch else branch
            if resolved.get("type") != "null":
                variants.extend(_extract_object_variants(resolved, spec))
        return variants
    return [schema]


def test_docs_page_renders_schema_form_builder_and_persist_authorization() -> None:
    """Custom /docs page serves Swagger UI with schema-driven form builder and auto-auth assets."""
    client = TestClient(app)
    resp = client.get("/docs")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    html = resp.text
    assert "persistAuthorization" in html
    assert "window.ui = SwaggerUIBundle(" in html
    assert "__esSwaggerRequestInterceptor" in html
    assert "__esSwaggerResponseInterceptor" in html
    assert "es-form-card" in html
    assert '"/openapi.json"' in html

    spec = client.get("/openapi.json").json()
    assert "401" in spec["paths"]["/api/elders"]["post"]["responses"]


def test_every_json_request_body_resolves_to_object_properties() -> None:
    """Every JSON requestBody in OpenAPI resolves cleanly to concrete object fields."""
    client = TestClient(app)
    spec = client.get("/openapi.json").json()

    body_operations = []
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            if not isinstance(op, dict) or "requestBody" not in op:
                continue
            json_entry = op["requestBody"].get("content", {}).get("application/json")
            if not json_entry:
                continue
            body_operations.append((method.upper(), path, json_entry["schema"]))

    assert len(body_operations) >= 14
    for method, path, schema in body_operations:
        variants = _extract_object_variants(schema, spec)
        assert variants, f"{method} {path} resolved to zero object variants"
        for variant in variants:
            assert variant.get("type") == "object", f"{method} {path} variant is not object"
            assert isinstance(variant.get("properties"), dict) and len(variant["properties"]) >= 1


def test_swagger_docs_inline_js_syntax_and_dom_form_lifecycle() -> None:
    """Validate rendered Swagger UI inline JS syntax and form->JSON->Execute flow using Node."""
    if shutil.which("node") is None:
        pytest.skip("Node.js not available in environment")

    client = TestClient(app)
    html = client.get("/docs").text
    spec = client.get("/openapi.json").json()
    scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.DOTALL)
    assert len(scripts) >= 2

    # 1. Syntax-check every inline <script> block.
    for idx, script in enumerate(scripts):
        res = subprocess.run(
            ["node", "--check", "-"],
            input=script,
            text=True,
            capture_output=True,
            check=False,
        )
        assert res.returncode == 0, f"Script #{idx} syntax check failed: {res.stderr}"

    # 2. Execute the form builder script in a lightweight DOM harness against the real OpenAPI spec.
    custom_script = scripts[-1]
    harness = r"""
const assert = require("assert");
const SPEC = __SPEC_JSON__;

function makeClassList(el) {
  return {
    add(...names) { names.forEach(n => el._classes.add(n)); },
    remove(...names) { names.forEach(n => el._classes.delete(n)); },
    contains(n) { return el._classes.has(n); },
  };
}

function makeElement(tag) {
  const el = {
    tagName: tag.toUpperCase(),
    _classes: new Set(),
    _children: [],
    _listeners: {},
    _value: "",
    attributes: {},
    dataset: {},
    style: {},
    type: "",
    checked: false,
    required: false,
    disabled: false,
    readOnly: false,
    options: [],
    parentNode: null,
    get className() { return Array.from(this._classes).join(" "); },
    set className(v) { this._classes = new Set(String(v || "").split(/\s+/).filter(Boolean)); },
    get value() { return this._value; },
    set value(v) { this._value = String(v === undefined || v === null ? "" : v); },
    get innerHTML() { return ""; },
    set innerHTML(v) { if (v === "") { this._children.forEach(c => c.parentNode = null); this._children = []; } },
    set textContent(v) { this._text = String(v === undefined || v === null ? "" : v); },
    get textContent() {
      if (this._text !== undefined && this._children.length === 0) return this._text;
      return (this._text || "") + this._children.map(c => c.textContent).join("");
    },
    setAttribute(k, v) {
      this.attributes[k] = String(v);
      if (k === "data-es-field") this.dataset.esField = String(v);
    },
    getAttribute(k) { return this.attributes[k] || null; },
    setCustomValidity() {},
    focus() {},
    appendChild(child) {
      child.parentNode = this;
      this._children.push(child);
      if (this.tagName === "SELECT" && child.tagName === "OPTION") {
        this.options.push(child);
        if (child.selected || this._value === "") this._value = child.value;
      }
      return child;
    },
    insertBefore(newNode, refNode) {
      newNode.parentNode = this;
      const idx = refNode ? this._children.indexOf(refNode) : -1;
      if (idx === -1) this._children.push(newNode);
      else this._children.splice(idx, 0, newNode);
      return newNode;
    },
    insertAdjacentElement(pos, newNode) {
      if (pos === "afterend" && this.parentNode) {
        const idx = this.parentNode._children.indexOf(this);
        newNode.parentNode = this.parentNode;
        this.parentNode._children.splice(idx + 1, 0, newNode);
      }
    },
    remove() {
      if (this.parentNode) {
        const idx = this.parentNode._children.indexOf(this);
        if (idx !== -1) this.parentNode._children.splice(idx, 1);
        this.parentNode = null;
      }
    },
    addEventListener(type, fn, capture) {
      const key = (capture ? "cap:" : "") + type;
      this._listeners[key] = this._listeners[key] || [];
      this._listeners[key].push(fn);
    },
    dispatchEvent(evt) {
      const e = Object.assign({
        target: this,
        defaultPrevented: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() {},
      }, evt);
      (this._listeners[e.type] || []).forEach(fn => fn(e));
      return !e.defaultPrevented;
    },
    matches(sel) {
      if (!sel) return false;
      return sel.split(",").some(part => {
        part = part.trim();
        const attrMatch = part.match(/^\[data-es-field="([^"]+)"\]$/);
        if (attrMatch) return this.attributes["data-es-field"] === attrMatch[1];
        if (part === "textarea.body-param__text") {
          return this.tagName === "TEXTAREA" && this._classes.has("body-param__text");
        }
        const parts = part.split(/(?=[.#])/);
        return parts.every(tok => {
          if (tok.startsWith(".")) return this._classes.has(tok.slice(1));
          return this.tagName === tok.toUpperCase();
        });
      });
    },
    closest(sel) {
      let cur = this;
      while (cur) {
        if (cur.matches(sel)) return cur;
        cur = cur.parentNode;
      }
      return null;
    },
    querySelectorAll(sel) {
      const out = [];
      function walk(node) {
        for (const ch of node._children) {
          if (ch.matches(sel)) out.push(ch);
          walk(ch);
        }
      }
      walk(this);
      return out;
    },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
  };
  el.classList = makeClassList(el);
  return el;
}

const swaggerRoot = makeElement("div");
swaggerRoot.attributes.id = "swagger-ui";

function buildOpblock(method, path) {
  const op = makeElement("div");
  op.className = "opblock opblock-" + method.toLowerCase() + " is-open";
  const mEl = makeElement("span");
  mEl.className = "opblock-summary-method";
  mEl.textContent = method.toUpperCase();
  const pEl = makeElement("span");
  pEl.className = "opblock-summary-path";
  pEl.setAttribute("data-path", path);
  const rSec = makeElement("div");
  rSec.className = "opblock-section-request-body";
  const sHdr = makeElement("div");
  sHdr.className = "opblock-section-header";
  const bParam = makeElement("div");
  bParam.className = "body-param";
  const ta = makeElement("textarea");
  ta.className = "body-param__text";
  ta.value = "{}";
  bParam.appendChild(ta);
  rSec.appendChild(sHdr);
  rSec.appendChild(bParam);
  const exBtn = makeElement("button");
  exBtn.className = "btn execute";
  exBtn.textContent = "Execute";
  op.appendChild(mEl);
  op.appendChild(pEl);
  op.appendChild(rSec);
  op.appendChild(exBtn);
  swaggerRoot.appendChild(op);
  return { op, rSec, bParam, ta, exBtn };
}

// Mount POST /api/auth/login, POST /api/elders/{elder_id}/contacts, and POST /api/voice/interpret
const loginEls = buildOpblock("post", "/api/auth/login");
const loginOp = loginEls.op;
const reqSection = loginEls.rSec;
const bodyParam = loginEls.bParam;
const textarea = loginEls.ta;
const execBtn = loginEls.exBtn;
textarea.value = '{\n  "email": "string",\n  "password": "string"\n}';

const contactsEls = buildOpblock("post", "/api/elders/{elder_id}/contacts");
const voiceEls = buildOpblock("post", "/api/voice/interpret");

function HTMLTextAreaElement() {}
HTMLTextAreaElement.prototype = {
  get value() { return this._value; },
  set value(v) { this._value = String(v); },
};

const docBody = makeElement("body");
docBody.appendChild(swaggerRoot);

let domReadyCb = null;
let moCallback = null;
const doc = {
  createElement: makeElement,
  getElementById(id) {
    if (id === "swagger-ui") return swaggerRoot;
    return docBody._children.find(ch => ch.id === id || ch.attributes.id === id) || null;
  },
  querySelectorAll(sel) {
    if (sel === "#swagger-ui .opblock.is-open") return swaggerRoot.querySelectorAll(".opblock.is-open");
    return swaggerRoot.querySelectorAll(sel);
  },
  addEventListener(type, fn) { if (type === "DOMContentLoaded") domReadyCb = fn; },
};

const preauthCalls = [];
global.window = global;
global.location = { origin: "http://127.0.0.1:8000" };
global.ui = {
  preauthorizeApiKey(scheme, token) {
    preauthCalls.push({ scheme, token });
  },
};
global.HTMLTextAreaElement = HTMLTextAreaElement;
global.document = doc;
global.Event = function Event(type) { this.type = type; };
global.MutationObserver = function MutationObserver(cb) {
  moCallback = cb;
  this.observe = function () {};
};
global.fetch = function () {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(SPEC) });
};

eval(__CUSTOM_SCRIPT__);

(async () => {
  assert(domReadyCb, "DOMContentLoaded listener was registered");
  domReadyCb();
  await new Promise(r => setTimeout(r, 80));

  const card = reqSection.querySelector(".es-form-card");
  assert(card, "Form card should be mounted inside request body section");
  assert(bodyParam.classList.contains("es-raw-hidden"), "Raw JSON textarea container should be hidden in Form View");

  const emailInput = card.querySelector('[data-es-field="email"]');
  const passwordInput = card.querySelector('[data-es-field="password"]');
  assert(emailInput && emailInput.type === "email", "Email field should render as email input");
  assert(passwordInput && passwordInput.type === "password", "Password field should render as password input");
  assert.strictEqual(emailInput.value, "", "Email input should start empty rather than synthetic string");

  // Empty Execute should be blocked by validation
  let blocked = false;
  (loginOp._listeners["cap:click"] || []).forEach(fn => {
    fn({
      target: execBtn,
      preventDefault() { blocked = true; },
      stopPropagation() {},
    });
  });
  assert(blocked, "Empty required fields must block Execute");

  // Fill fields and click Execute
  emailInput.value = "lakshmi@example.com";
  emailInput.dispatchEvent({ type: "input" });
  passwordInput.value = "StrongPass123!";
  passwordInput.dispatchEvent({ type: "input" });

  let blockedAfterFill = false;
  (loginOp._listeners["cap:click"] || []).forEach(fn => {
    fn({
      target: execBtn,
      preventDefault() { blockedAfterFill = true; },
      stopPropagation() {},
    });
  });
  assert(!blockedAfterFill, "Valid fields must allow Execute");

  const parsedTextarea = JSON.parse(textarea.value);
  assert.deepStrictEqual(parsedTextarea, {
    email: "lakshmi@example.com",
    password: "StrongPass123!",
  });

  const intercepted = window.__esSwaggerRequestInterceptor({
    method: "post",
    headers: {},
    body: "{}",
  });
  assert.deepStrictEqual(JSON.parse(intercepted.body), {
    email: "lakshmi@example.com",
    password: "StrongPass123!",
  });

  // Verify multi-variant anyOf form (single contact -> batch array of contacts)
  const contactsCard = contactsEls.rSec.querySelector(".es-form-card");
  assert(contactsCard, "Contacts form card should mount");
  const variantSelect = contactsCard.querySelector(".es-variant-picker").querySelector("select");
  assert.strictEqual(variantSelect.options.length, 2, "Contacts should show single and batch variants");
  contactsCard.querySelector('[data-es-field="name"]').value = "Ananya";
  contactsCard.querySelector('[data-es-field="name"]').dispatchEvent({ type: "input" });
  contactsCard.querySelector('[data-es-field="phone"]').value = "+919876543210";
  contactsCard.querySelector('[data-es-field="phone"]').dispatchEvent({ type: "input" });
  contactsCard.querySelector('[data-es-field="priority"]').value = "1";
  contactsCard.querySelector('[data-es-field="priority"]').dispatchEvent({ type: "input" });
  assert.deepStrictEqual(JSON.parse(contactsEls.ta.value), {
    name: "Ananya",
    phone: "+919876543210",
    priority: 1,
    preferred_language: "en",
    enabled: true,
  });

  // Verify voice interpret endpoint renders enum selects, textarea, and float number
  const voiceCard = voiceEls.rSec.querySelector(".es-form-card");
  assert(voiceCard, "Voice interpret form card should mount");
  const transcriptEl = voiceCard.querySelector('[data-es-field="transcript"]');
  assert.strictEqual(transcriptEl.tagName, "TEXTAREA", "Transcript should render as textarea");
  transcriptEl.value = "Help me please";
  transcriptEl.dispatchEvent({ type: "input" });
  const confEl = voiceCard.querySelector('[data-es-field="confidence"]');
  confEl.value = "0.85";
  confEl.dispatchEvent({ type: "input" });
  assert.deepStrictEqual(JSON.parse(voiceEls.ta.value), {
    transcript: "Help me please",
    locale: "en-IN",
    context: "NONE",
    confidence: 0.85,
  });

  // Verify auto-authorization on 201 /api/auth/register and 200 /api/auth/login responses
  window.__esSwaggerResponseInterceptor({
    status: 201,
    url: "http://127.0.0.1:8000/api/auth/register",
    text: JSON.stringify({
      access_token: "reg.jwt.token",
      user: { email: "newuser@example.com" },
    }),
  });
  window.__esSwaggerResponseInterceptor({
    status: 200,
    url: "http://127.0.0.1:8000/api/auth/login",
    text: JSON.stringify({
      access_token: "login.jwt.token",
      user: { email: "lakshmi@example.com" },
    }),
  });
  window.__esSwaggerResponseInterceptor({
    status: 401,
    url: "http://127.0.0.1:8000/api/auth/login",
    text: "{}",
  });
  assert.deepStrictEqual(preauthCalls, [
    { scheme: "HTTPBearer", token: "reg.jwt.token" },
    { scheme: "HTTPBearer", token: "login.jwt.token" },
  ]);
  const authBanner = doc.getElementById("es-auto-auth-banner");
  assert(authBanner && authBanner.textContent.includes("lakshmi@example.com"));
})();
"""
    test_script = harness.replace("__SPEC_JSON__", json.dumps(spec)).replace(
        "__CUSTOM_SCRIPT__", json.dumps(custom_script)
    )
    # Replace eval("__CUSTOM_SCRIPT__") argument cleanly (above already serialized custom_script as JSON string)
    proc = subprocess.run(
        ["node", "-"],
        input=test_script,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node DOM harness failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
