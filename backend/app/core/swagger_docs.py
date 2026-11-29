"""Custom Swagger UI renderer that generates schema-driven input forms for JSON request bodies."""

import json
from typing import Any, Dict, Optional

from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

_SWAGGER_FORM_STYLE = """
<style>
  .es-form-card {
    margin: 10px 0 14px;
    padding: 14px 16px;
    border: 1px solid #d0d7de;
    border-radius: 8px;
    background: #ffffff;
    box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  .es-form-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding-bottom: 10px;
    margin-bottom: 12px;
    border-bottom: 1px solid #eaecf0;
  }
  .es-form-heading {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .es-form-title {
    font-size: 13px;
    font-weight: 700;
    color: #1f2937;
  }
  .es-form-subtitle {
    font-size: 11px;
    color: #6b7280;
  }
  .es-form-actions {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .es-mode-btn {
    padding: 4px 10px;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    background: #f8fafc;
    color: #334155;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .es-mode-btn:hover {
    background: #eef2f6;
  }
  .es-mode-btn.is-active {
    background: #0f766e;
    border-color: #0f766e;
    color: #ffffff;
  }
  .es-schema-form {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .es-variant-picker {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 10px 12px;
    border-radius: 6px;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
  }
  .es-fields-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 12px 14px;
  }
  .es-field {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .es-field-full {
    grid-column: 1 / -1;
  }
  .es-label-row {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 600;
    color: #1e293b;
  }
  .es-req-mark {
    color: #dc2626;
    font-weight: 700;
  }
  .es-opt-badge {
    font-size: 11px;
    font-weight: 500;
    color: #64748b;
  }
  .es-input-wrap {
    display: flex;
    align-items: stretch;
    gap: 6px;
  }
  .es-input,
  .es-select,
  .es-textarea {
    width: 100%;
    box-sizing: border-box;
    padding: 8px 10px;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background: #ffffff;
    color: #0f172a;
    font-size: 13px;
    line-height: 1.4;
    font-family: inherit;
  }
  .es-input:focus,
  .es-select:focus,
  .es-textarea:focus {
    outline: none;
    border-color: #0f766e;
    box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.14);
  }
  .es-input.is-invalid,
  .es-select.is-invalid,
  .es-textarea.is-invalid {
    border-color: #dc2626;
    background: #fef2f2;
  }
  .es-input[readonly] {
    background: #f1f5f9;
    color: #475569;
  }
  .es-pw-toggle {
    flex-shrink: 0;
    padding: 0 10px;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background: #f8fafc;
    color: #334155;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .es-check-row {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-height: 36px;
    padding: 6px 10px;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background: #f8fafc;
    font-size: 13px;
    color: #1e293b;
    cursor: pointer;
  }
  .es-check-row input[type="checkbox"] {
    width: 16px;
    height: 16px;
    accent-color: #0f766e;
    cursor: pointer;
  }
  .es-hint {
    font-size: 11px;
    color: #64748b;
    line-height: 1.35;
  }
  .es-field-error {
    display: none;
    font-size: 11px;
    font-weight: 600;
    color: #dc2626;
  }
  .es-field-error.is-visible {
    display: block;
  }
  .es-array-box,
  .es-object-box {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 10px 12px;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    background: #f8fafc;
  }
  .es-array-item {
    padding: 10px 12px;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background: #ffffff;
  }
  .es-array-item-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
    font-size: 12px;
    font-weight: 700;
    color: #334155;
  }
  .es-form-summary-error {
    display: none;
    padding: 8px 10px;
    border-radius: 6px;
    border: 1px solid #fca5a5;
    background: #fef2f2;
    color: #b91c1c;
    font-size: 12px;
    font-weight: 600;
  }
  .es-form-summary-error.is-visible {
    display: block;
  }
  .es-raw-hidden {
    display: none !important;
  }
  .es-auth-banner {
    margin: 12px auto 0;
    max-width: 1460px;
    padding: 10px 16px;
    border: 1px solid #86efac;
    border-radius: 6px;
    background: #f0fdf4;
    color: #166534;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 13px;
    font-weight: 600;
  }
</style>
"""

_SWAGGER_FORM_SCRIPT_TEMPLATE = r"""
<script>
(function () {
  const OPENAPI_URL = __OPENAPI_URL__;
  let specPromise = null;
  let pendingExecuteSync = null;

  function loadSpec() {
    if (!specPromise) {
      specPromise = fetch(OPENAPI_URL, { credentials: "same-origin" })
        .then(function (resp) {
          if (!resp.ok) {
            throw new Error("Failed to load OpenAPI spec");
          }
          return resp.json();
        })
        .catch(function () {
          return null;
        });
    }
    return specPromise;
  }

  function decodePointerSegment(segment) {
    return segment.replace(/~1/g, "/").replace(/~0/g, "~");
  }

  function resolveRef(ref, spec) {
    if (!ref || typeof ref !== "string" || !ref.startsWith("#/")) {
      return null;
    }
    const parts = ref.slice(2).split("/").map(decodePointerSegment);
    let current = spec;
    for (let i = 0; i < parts.length; i += 1) {
      if (current && typeof current === "object" && parts[i] in current) {
        current = current[parts[i]];
      } else {
        return null;
      }
    }
    return current;
  }

  function resolveSchema(schema, spec, seenRefs) {
    if (!schema || typeof schema !== "object") {
      return {};
    }
    const seen = seenRefs || new Set();
    let merged = Object.assign({}, schema);
    if (merged.$ref) {
      if (seen.has(merged.$ref)) {
        return merged;
      }
      seen.add(merged.$ref);
      const target = resolveRef(merged.$ref, spec);
      if (target) {
        const refValue = merged.$ref;
        delete merged.$ref;
        const resolvedTarget = resolveSchema(target, spec, seen);
        merged = Object.assign({}, resolvedTarget, merged);
        if (!merged.title && resolvedTarget.title) {
          merged.title = resolvedTarget.title;
        }
        if (!merged.title && typeof refValue === "string") {
          merged.title = refValue.split("/").pop();
        }
      }
    }
    return merged;
  }

  function normalizeSchemaNode(rawSchema, spec) {
    const resolved = resolveSchema(rawSchema, spec);
    const branchList = Array.isArray(resolved.anyOf)
      ? resolved.anyOf
      : Array.isArray(resolved.oneOf)
      ? resolved.oneOf
      : null;

    if (!branchList) {
      return {
        schema: resolved,
        nullable: Boolean(resolved.nullable),
        variants: null,
      };
    }

    const resolvedBranches = branchList.map(function (b) {
      return resolveSchema(b, spec);
    });
    const nonNullBranches = resolvedBranches.filter(function (b) {
      return b.type !== "null";
    });
    const nullable = resolvedBranches.some(function (b) {
      return b.type === "null";
    });

    if (nonNullBranches.length === 1) {
      const merged = Object.assign({}, nonNullBranches[0]);
      ["title", "description", "default", "examples", "example"].forEach(function (k) {
        if (resolved[k] !== undefined && merged[k] === undefined) {
          merged[k] = resolved[k];
        }
      });
      return {
        schema: merged,
        nullable: nullable,
        variants: null,
      };
    }

    return {
      schema: resolved,
      nullable: nullable,
      variants: nonNullBranches.map(function (b, idx) {
        return {
          label: b.title || b.description || ("Option " + (idx + 1)),
          schema: b,
        };
      }),
    };
  }

  function prettifyName(name) {
    return String(name || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, function (c) {
        return c.toUpperCase();
      });
  }

  function getExampleValue(schema) {
    if (Array.isArray(schema.examples) && schema.examples.length > 0) {
      return schema.examples[0];
    }
    if (schema.example !== undefined) {
      return schema.example;
    }
    return undefined;
  }

  function inferScalarType(schema, fieldName) {
    const lower = String(fieldName || "").toLowerCase();
    if (schema.type === "boolean") {
      return "boolean";
    }
    if (schema.type === "integer") {
      return "integer";
    }
    if (schema.type === "number") {
      return "number";
    }
    if (schema.format === "email" || lower.includes("email")) {
      return "email";
    }
    if (schema.format === "password" || lower.includes("password")) {
      return "password";
    }
    if (
      (schema.maxLength && schema.maxLength >= 250) ||
      lower === "transcript" ||
      lower === "note" ||
      lower === "reason"
    ) {
      return "textarea";
    }
    return "text";
  }

  function buildHintsText(schema, exampleVal) {
    const parts = [];
    if (schema.description) {
      parts.push(schema.description);
    }
    if (schema.const !== undefined) {
      parts.push("Fixed value: " + String(schema.const));
    }
    if (schema.minLength !== undefined && schema.maxLength !== undefined) {
      if (schema.minLength === schema.maxLength) {
        parts.push("Exact length: " + schema.minLength);
      } else {
        parts.push(schema.minLength + "-" + schema.maxLength + " chars");
      }
    } else if (schema.minLength !== undefined) {
      parts.push("Min " + schema.minLength + " chars");
    } else if (schema.maxLength !== undefined) {
      parts.push("Max " + schema.maxLength + " chars");
    }
    if (schema.minimum !== undefined && schema.maximum !== undefined) {
      parts.push("Range: " + schema.minimum + " to " + schema.maximum);
    } else if (schema.minimum !== undefined) {
      parts.push("Min: " + schema.minimum);
    } else if (schema.maximum !== undefined) {
      parts.push("Max: " + schema.maximum);
    }
    if (exampleVal !== undefined && schema.default === undefined && !schema.enum) {
      parts.push("Example: " + String(exampleVal));
    }
    return parts.join(" • ");
  }

  function syncSwaggerTextarea(textarea, jsonString) {
    if (!textarea) {
      return;
    }
    const descriptor = Object.getOwnPropertyDescriptor(
      window.HTMLTextAreaElement.prototype,
      "value"
    );
    if (descriptor && descriptor.set) {
      descriptor.set.call(textarea, jsonString);
    } else {
      textarea.value = jsonString;
    }
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    textarea.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function extractOperationMeta(opblock) {
    const methodEl = opblock.querySelector(".opblock-summary-method");
    const pathEl = opblock.querySelector(".opblock-summary-path");
    if (!methodEl || !pathEl) {
      return null;
    }
    const method = methodEl.textContent.trim().toLowerCase();
    const rawPath =
      pathEl.getAttribute("data-path") ||
      pathEl.textContent.replace(/\u200B/g, "").trim();
    return { method: method, path: rawPath };
  }

  function getRequestJsonSchema(spec, meta) {
    if (!spec || !spec.paths || !meta) {
      return null;
    }
    const pathEntry = spec.paths[meta.path];
    if (!pathEntry) {
      return null;
    }
    const opEntry = pathEntry[meta.method];
    if (!opEntry || !opEntry.requestBody || !opEntry.requestBody.content) {
      return null;
    }
    const jsonContent = opEntry.requestBody.content["application/json"];
    if (!jsonContent || !jsonContent.schema) {
      return null;
    }
    return jsonContent.schema;
  }

  function createFieldController(name, rawFieldSchema, isRequired, spec, initialValue, onAnyChange) {
    const normalized = normalizeSchemaNode(rawFieldSchema, spec);
    const schema = normalized.schema;
    const labelText = schema.title || prettifyName(name);
    const exampleVal = getExampleValue(schema);

    if (schema.type === "array") {
      return createArrayController(
        name,
        labelText,
        schema,
        isRequired,
        spec,
        initialValue,
        onAnyChange
      );
    }

    if (schema.type === "object" && schema.properties) {
      return createObjectController(
        name,
        labelText,
        schema,
        isRequired,
        spec,
        initialValue,
        onAnyChange
      );
    }

    const wrapper = document.createElement("div");
    wrapper.className = "es-field";

    const labelRow = document.createElement("label");
    labelRow.className = "es-label-row";
    labelRow.textContent = labelText;

    if (isRequired) {
      const reqMark = document.createElement("span");
      reqMark.className = "es-req-mark";
      reqMark.textContent = "*";
      reqMark.title = "Required";
      labelRow.appendChild(reqMark);
    } else {
      const optBadge = document.createElement("span");
      optBadge.className = "es-opt-badge";
      optBadge.textContent = "(optional)";
      labelRow.appendChild(optBadge);
    }
    wrapper.appendChild(labelRow);

    const errorEl = document.createElement("div");
    errorEl.className = "es-field-error";

    function setError(message) {
      if (message) {
        errorEl.textContent = message;
        errorEl.classList.add("is-visible");
        if (controlEl) {
          controlEl.classList.add("is-invalid");
          if (typeof controlEl.setCustomValidity === "function") {
            controlEl.setCustomValidity(message);
          }
        }
      } else {
        errorEl.textContent = "";
        errorEl.classList.remove("is-visible");
        if (controlEl) {
          controlEl.classList.remove("is-invalid");
          if (typeof controlEl.setCustomValidity === "function") {
            controlEl.setCustomValidity("");
          }
        }
      }
    }

    let controlEl = null;
    const scalarType = inferScalarType(schema, name);
    const defaultVal =
      initialValue !== undefined
        ? initialValue
        : schema.const !== undefined
        ? schema.const
        : schema.default;

    if (scalarType === "textarea") {
      wrapper.classList.add("es-field-full");
    }

    if (schema.const !== undefined) {
      controlEl = document.createElement("input");
      controlEl.type = "text";
      controlEl.className = "es-input";
      controlEl.readOnly = true;
      controlEl.value = String(schema.const);
      wrapper.appendChild(controlEl);
    } else if (Array.isArray(schema.enum) && schema.enum.length > 0) {
      controlEl = document.createElement("select");
      controlEl.className = "es-select";
      if (!isRequired || defaultVal === undefined) {
        const blankOpt = document.createElement("option");
        blankOpt.value = "";
        blankOpt.textContent = isRequired ? "-- Select " + labelText + " --" : "-- None --";
        controlEl.appendChild(blankOpt);
      }
      schema.enum.forEach(function (optVal) {
        const opt = document.createElement("option");
        opt.value = String(optVal);
        opt.textContent = String(optVal);
        if (defaultVal !== undefined && String(defaultVal) === String(optVal)) {
          opt.selected = true;
        }
        controlEl.appendChild(opt);
      });
      wrapper.appendChild(controlEl);
    } else if (scalarType === "boolean") {
      const checkRow = document.createElement("label");
      checkRow.className = "es-check-row";
      controlEl = document.createElement("input");
      controlEl.type = "checkbox";
      controlEl.checked = Boolean(defaultVal);
      const checkText = document.createElement("span");
      checkText.textContent = controlEl.checked ? "Enabled (true)" : "Disabled (false)";
      controlEl.addEventListener("change", function () {
        checkText.textContent = controlEl.checked ? "Enabled (true)" : "Disabled (false)";
      });
      checkRow.appendChild(controlEl);
      checkRow.appendChild(checkText);
      wrapper.appendChild(checkRow);
    } else if (scalarType === "textarea") {
      controlEl = document.createElement("textarea");
      controlEl.className = "es-textarea";
      controlEl.rows = 2;
      if (defaultVal !== undefined && defaultVal !== null) {
        controlEl.value = String(defaultVal);
      }
      if (exampleVal !== undefined) {
        controlEl.placeholder = String(exampleVal);
      }
      wrapper.appendChild(controlEl);
    } else if (scalarType === "password") {
      const inputWrap = document.createElement("div");
      inputWrap.className = "es-input-wrap";
      controlEl = document.createElement("input");
      controlEl.type = "password";
      controlEl.className = "es-input";
      controlEl.autocomplete = "off";
      if (defaultVal !== undefined && defaultVal !== null) {
        controlEl.value = String(defaultVal);
      }
      if (exampleVal !== undefined) {
        controlEl.placeholder = String(exampleVal);
      }
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "es-pw-toggle";
      toggleBtn.textContent = "Show";
      toggleBtn.addEventListener("click", function () {
        const showing = controlEl.type === "text";
        controlEl.type = showing ? "password" : "text";
        toggleBtn.textContent = showing ? "Show" : "Hide";
      });
      inputWrap.appendChild(controlEl);
      inputWrap.appendChild(toggleBtn);
      wrapper.appendChild(inputWrap);
    } else {
      controlEl = document.createElement("input");
      controlEl.className = "es-input";
      if (scalarType === "integer" || scalarType === "number") {
        controlEl.type = "number";
        controlEl.step = scalarType === "integer" ? "1" : "any";
        if (schema.minimum !== undefined) {
          controlEl.min = String(schema.minimum);
        }
        if (schema.maximum !== undefined) {
          controlEl.max = String(schema.maximum);
        }
      } else if (scalarType === "email") {
        controlEl.type = "email";
      } else {
        controlEl.type = "text";
      }
      if (defaultVal !== undefined && defaultVal !== null) {
        controlEl.value = String(defaultVal);
      }
      if (exampleVal !== undefined) {
        controlEl.placeholder = String(exampleVal);
      } else if (scalarType === "integer" || scalarType === "number") {
        controlEl.placeholder =
          schema.minimum !== undefined ? "e.g. " + schema.minimum : "Enter number";
      } else if (name.toLowerCase() === "scheduled_time") {
        controlEl.placeholder = "08:00";
      } else {
        controlEl.placeholder = "Enter " + labelText;
      }
      wrapper.appendChild(controlEl);
    }

    if (controlEl) {
      controlEl.setAttribute("data-es-field", name);
      if (isRequired && scalarType !== "boolean") {
        controlEl.required = true;
      }
      const onChange = function () {
        setError("");
        onAnyChange();
      };
      controlEl.addEventListener("input", onChange);
      controlEl.addEventListener("change", onChange);
    }

    const hintText = buildHintsText(schema, exampleVal);
    if (hintText) {
      const hintEl = document.createElement("div");
      hintEl.className = "es-hint";
      hintEl.textContent = hintText;
      wrapper.appendChild(hintEl);
    }
    wrapper.appendChild(errorEl);

    function readValue() {
      if (schema.const !== undefined) {
        return { present: true, value: schema.const };
      }
      if (scalarType === "boolean") {
        return { present: true, value: Boolean(controlEl.checked) };
      }
      const raw = controlEl.value;
      const trimmed = raw.trim();
      if (trimmed === "") {
        if (!isRequired) {
          return { present: false, value: undefined };
        }
        if (normalized.nullable) {
          return { present: true, value: null };
        }
        return { present: false, value: undefined };
      }
      if (schema.type === "integer") {
        return { present: true, value: parseInt(trimmed, 10) };
      }
      if (schema.type === "number") {
        return { present: true, value: Number(trimmed) };
      }
      return { present: true, value: raw };
    }

    function validate() {
      if (schema.const !== undefined || scalarType === "boolean") {
        setError("");
        return true;
      }
      const raw = controlEl.value;
      const trimmed = raw.trim();
      if (trimmed === "") {
        if (isRequired && !normalized.nullable) {
          setError(labelText + " is required.");
          return false;
        }
        setError("");
        return true;
      }

      if (schema.type === "integer" || schema.type === "number") {
        const num = Number(trimmed);
        if (!Number.isFinite(num)) {
          setError(labelText + " must be a valid number.");
          return false;
        }
        if (schema.type === "integer" && !Number.isInteger(num)) {
          setError(labelText + " must be a whole number.");
          return false;
        }
        if (schema.minimum !== undefined && num < schema.minimum) {
          setError(labelText + " must be at least " + schema.minimum + ".");
          return false;
        }
        if (schema.maximum !== undefined && num > schema.maximum) {
          setError(labelText + " must be at most " + schema.maximum + ".");
          return false;
        }
      } else {
        const valToCheck = scalarType === "email" ? trimmed : raw;
        if (schema.minLength !== undefined && valToCheck.length < schema.minLength) {
          setError(labelText + " must be at least " + schema.minLength + " characters.");
          return false;
        }
        if (schema.maxLength !== undefined && valToCheck.length > schema.maxLength) {
          setError(labelText + " must be at most " + schema.maxLength + " characters.");
          return false;
        }
        if (scalarType === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
          setError("Enter a valid email address.");
          return false;
        }
      }
      setError("");
      return true;
    }

    function setValue(val) {
      if (schema.const !== undefined) {
        return;
      }
      if (scalarType === "boolean") {
        controlEl.checked = Boolean(val);
        controlEl.dispatchEvent(new Event("change", { bubbles: true }));
        return;
      }
      if (val === null || val === undefined) {
        controlEl.value = schema.default !== undefined ? String(schema.default) : "";
      } else {
        controlEl.value = String(val);
      }
      setError("");
    }

    return {
      element: wrapper,
      readValue: readValue,
      validate: validate,
      setValue: setValue,
    };
  }

  function createObjectController(name, labelText, schema, isRequired, spec, initialValue, onAnyChange) {
    const box = document.createElement("div");
    box.className = name ? "es-field es-field-full" : "";

    if (name) {
      const labelRow = document.createElement("div");
      labelRow.className = "es-label-row";
      labelRow.textContent = labelText;
      box.appendChild(labelRow);
    }

    const innerContainer = document.createElement("div");
    innerContainer.className = name ? "es-object-box" : "";

    const grid = document.createElement("div");
    grid.className = "es-fields-grid";

    const props = schema.properties || {};
    const requiredSet = new Set(Array.isArray(schema.required) ? schema.required : []);
    const fieldControllers = [];
    const initObj =
      initialValue && typeof initialValue === "object" && !Array.isArray(initialValue)
        ? initialValue
        : {};

    Object.keys(props).forEach(function (propName) {
      const ctrl = createFieldController(
        propName,
        props[propName],
        requiredSet.has(propName),
        spec,
        initObj[propName],
        onAnyChange
      );
      fieldControllers.push({ key: propName, ctrl: ctrl });
      grid.appendChild(ctrl.element);
    });

    innerContainer.appendChild(grid);
    box.appendChild(innerContainer);

    function readValue() {
      const obj = {};
      fieldControllers.forEach(function (entry) {
        const res = entry.ctrl.readValue();
        if (res.present) {
          obj[entry.key] = res.value;
        }
      });
      return { present: true, value: obj };
    }

    function validate() {
      let allOk = true;
      fieldControllers.forEach(function (entry) {
        if (!entry.ctrl.validate()) {
          allOk = false;
        }
      });
      return allOk;
    }

    function setValue(val) {
      const source = val && typeof val === "object" && !Array.isArray(val) ? val : {};
      fieldControllers.forEach(function (entry) {
        entry.ctrl.setValue(source[entry.key]);
      });
    }

    return {
      element: box,
      readValue: readValue,
      validate: validate,
      setValue: setValue,
    };
  }

  function createArrayController(name, labelText, schema, isRequired, spec, initialValue, onAnyChange) {
    const wrapper = document.createElement("div");
    wrapper.className = "es-field es-field-full";

    const labelRow = document.createElement("div");
    labelRow.className = "es-label-row";
    labelRow.textContent = labelText;
    if (isRequired) {
      const reqMark = document.createElement("span");
      reqMark.className = "es-req-mark";
      reqMark.textContent = "*";
      labelRow.appendChild(reqMark);
    }
    wrapper.appendChild(labelRow);

    const arrayBox = document.createElement("div");
    arrayBox.className = "es-array-box";
    wrapper.appendChild(arrayBox);

    const itemsList = document.createElement("div");
    itemsList.className = "es-schema-form";
    arrayBox.appendChild(itemsList);

    const errorEl = document.createElement("div");
    errorEl.className = "es-field-error";
    wrapper.appendChild(errorEl);

    const itemSchema = resolveSchema(schema.items || {}, spec);
    const minItems = typeof schema.minItems === "number" ? schema.minItems : 0;
    const maxItems = typeof schema.maxItems === "number" ? schema.maxItems : 50;
    const itemControllers = [];

    function refreshItemHeaders() {
      itemControllers.forEach(function (entry, idx) {
        entry.titleEl.textContent = (itemSchema.title || "Item") + " #" + (idx + 1);
        entry.removeBtn.disabled = itemControllers.length <= minItems;
      });
      addBtn.disabled = itemControllers.length >= maxItems;
    }

    function addItem(itemVal) {
      if (itemControllers.length >= maxItems) {
        return;
      }
      const card = document.createElement("div");
      card.className = "es-array-item";

      const head = document.createElement("div");
      head.className = "es-array-item-head";
      const titleEl = document.createElement("span");
      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "es-mode-btn";
      removeBtn.textContent = "Remove";
      head.appendChild(titleEl);
      head.appendChild(removeBtn);
      card.appendChild(head);

      const innerCtrl =
        itemSchema.type === "object" && itemSchema.properties
          ? createObjectController("", "", itemSchema, true, spec, itemVal, onAnyChange)
          : createFieldController("value", itemSchema, true, spec, itemVal, onAnyChange);
      card.appendChild(innerCtrl.element);

      const entry = {
        card: card,
        titleEl: titleEl,
        removeBtn: removeBtn,
        ctrl: innerCtrl,
      };
      removeBtn.addEventListener("click", function () {
        if (itemControllers.length <= minItems) {
          return;
        }
        const idx = itemControllers.indexOf(entry);
        if (idx !== -1) {
          itemControllers.splice(idx, 1);
          card.remove();
          refreshItemHeaders();
          onAnyChange();
        }
      });

      itemControllers.push(entry);
      itemsList.appendChild(card);
      refreshItemHeaders();
    }

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "es-mode-btn";
    addBtn.style.alignSelf = "flex-start";
    addBtn.textContent = "+ Add " + (itemSchema.title || "Item");
    addBtn.addEventListener("click", function () {
      addItem(undefined);
      onAnyChange();
    });
    arrayBox.appendChild(addBtn);

    function setValue(arr) {
      itemsList.innerHTML = "";
      itemControllers.length = 0;
      const sourceArr = Array.isArray(arr) ? arr : [];
      const count = Math.max(sourceArr.length, minItems, 1);
      for (let i = 0; i < count && i < maxItems; i += 1) {
        addItem(sourceArr[i]);
      }
      errorEl.textContent = "";
      errorEl.classList.remove("is-visible");
    }

    setValue(initialValue);

    function readValue() {
      const vals = itemControllers.map(function (entry) {
        return entry.ctrl.readValue().value;
      });
      return { present: true, value: vals };
    }

    function validate() {
      if (itemControllers.length < minItems) {
        errorEl.textContent = labelText + " requires at least " + minItems + " item(s).";
        errorEl.classList.add("is-visible");
        return false;
      }
      let ok = true;
      itemControllers.forEach(function (entry) {
        if (!entry.ctrl.validate()) {
          ok = false;
        }
      });
      errorEl.textContent = "";
      errorEl.classList.remove("is-visible");
      return ok;
    }

    return {
      element: wrapper,
      readValue: readValue,
      validate: validate,
      setValue: setValue,
    };
  }

  function buildBodyForm(opblock, rawRequestSchema, spec) {
    const reqSection = opblock.querySelector(".opblock-section-request-body");
    const textarea = reqSection ? reqSection.querySelector("textarea.body-param__text") : null;
    if (!reqSection || !textarea) {
      return;
    }
    if (reqSection.querySelector(".es-form-card")) {
      return;
    }

    const normalizedRoot = normalizeSchemaNode(rawRequestSchema, spec);
    const hasObjectForm =
      normalizedRoot.variants ||
      (normalizedRoot.schema && normalizedRoot.schema.type === "object" && normalizedRoot.schema.properties);
    if (!hasObjectForm) {
      return;
    }

    const card = document.createElement("div");
    card.className = "es-form-card";

    const toolbar = document.createElement("div");
    toolbar.className = "es-form-toolbar";

    const heading = document.createElement("div");
    heading.className = "es-form-heading";
    const titleEl = document.createElement("div");
    titleEl.className = "es-form-title";
    titleEl.textContent = "Request Parameters";
    const subEl = document.createElement("div");
    subEl.className = "es-form-subtitle";
    subEl.textContent = "Fill in the fields below. Values are converted to JSON when you click Execute.";
    heading.appendChild(titleEl);
    heading.appendChild(subEl);
    toolbar.appendChild(heading);

    const actions = document.createElement("div");
    actions.className = "es-form-actions";
    const formModeBtn = document.createElement("button");
    formModeBtn.type = "button";
    formModeBtn.className = "es-mode-btn is-active";
    formModeBtn.textContent = "Form View";
    const rawModeBtn = document.createElement("button");
    rawModeBtn.type = "button";
    rawModeBtn.className = "es-mode-btn";
    rawModeBtn.textContent = "Raw JSON";
    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.className = "es-mode-btn";
    resetBtn.textContent = "Reset";
    actions.appendChild(formModeBtn);
    actions.appendChild(rawModeBtn);
    actions.appendChild(resetBtn);
    toolbar.appendChild(actions);
    card.appendChild(toolbar);

    const formEl = document.createElement("form");
    formEl.className = "es-schema-form";
    formEl.noValidate = true;
    formEl.addEventListener("submit", function (evt) {
      evt.preventDefault();
      const execBtn = opblock.querySelector(".btn.execute");
      if (execBtn) {
        execBtn.click();
      }
    });

    const summaryError = document.createElement("div");
    summaryError.className = "es-form-summary-error";

    let activeVariantIdx = 0;
    let activeController = null;
    const bodyHolder = document.createElement("div");

    function getCurrentJsonString() {
      if (!activeController) {
        return "{}";
      }
      const res = activeController.readValue();
      return JSON.stringify(res.value || {}, null, 2);
    }

    function syncNow() {
      if (card.dataset.mode === "raw") {
        return;
      }
      const currentTextarea = reqSection.querySelector("textarea.body-param__text");
      if (!currentTextarea) {
        return;
      }
      summaryError.textContent = "";
      summaryError.classList.remove("is-visible");
      syncSwaggerTextarea(currentTextarea, getCurrentJsonString());
    }

    function mountController(variantSchema, seedData) {
      bodyHolder.innerHTML = "";
      activeController = createObjectController(
        "",
        "",
        variantSchema,
        true,
        spec,
        seedData,
        syncNow
      );
      bodyHolder.appendChild(activeController.element);
    }

    if (normalizedRoot.variants && normalizedRoot.variants.length > 1) {
      const pickerWrap = document.createElement("div");
      pickerWrap.className = "es-variant-picker";
      const pickerLabel = document.createElement("label");
      pickerLabel.className = "es-label-row";
      pickerLabel.textContent = "Input Format";
      const variantSelect = document.createElement("select");
      variantSelect.className = "es-select";

      normalizedRoot.variants.forEach(function (variant, idx) {
        const opt = document.createElement("option");
        opt.value = String(idx);
        opt.textContent = variant.label;
        if (idx === activeVariantIdx) {
          opt.selected = true;
        }
        variantSelect.appendChild(opt);
      });

      variantSelect.addEventListener("change", function () {
        activeVariantIdx = Number(variantSelect.value) || 0;
        mountController(normalizedRoot.variants[activeVariantIdx].schema, undefined);
        syncNow();
      });

      pickerWrap.appendChild(pickerLabel);
      pickerWrap.appendChild(variantSelect);
      formEl.appendChild(pickerWrap);
      mountController(normalizedRoot.variants[activeVariantIdx].schema, undefined);
    } else {
      mountController(normalizedRoot.schema, undefined);
    }

    formEl.appendChild(bodyHolder);
    formEl.appendChild(summaryError);
    card.appendChild(formEl);

    const sectionHeader = reqSection.querySelector(".opblock-section-header");
    if (sectionHeader && sectionHeader.parentNode === reqSection) {
      sectionHeader.insertAdjacentElement("afterend", card);
    } else {
      reqSection.insertBefore(card, reqSection.firstChild);
    }

    function setMode(mode, shouldImportFromTextarea) {
      card.dataset.mode = mode;
      const rawTarget = reqSection.querySelector(".body-param") || textarea;
      if (mode === "raw") {
        formModeBtn.classList.remove("is-active");
        rawModeBtn.classList.add("is-active");
        formEl.classList.add("es-raw-hidden");
        rawTarget.classList.remove("es-raw-hidden");
      } else {
        rawModeBtn.classList.remove("is-active");
        formModeBtn.classList.add("is-active");
        formEl.classList.remove("es-raw-hidden");
        rawTarget.classList.add("es-raw-hidden");
        if (shouldImportFromTextarea) {
          const currentTextarea = reqSection.querySelector("textarea.body-param__text");
          if (currentTextarea && activeController) {
            try {
              const parsed = JSON.parse(currentTextarea.value);
              if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                activeController.setValue(parsed);
              }
            } catch (_err) {
              // Keep existing form inputs if raw JSON was temporarily invalid.
            }
          }
        }
        syncNow();
      }
    }

    formModeBtn.addEventListener("click", function () {
      setMode("form", true);
    });
    rawModeBtn.addEventListener("click", function () {
      syncNow();
      setMode("raw");
    });
    resetBtn.addEventListener("click", function () {
      if (activeController) {
        activeController.setValue({});
      }
      summaryError.textContent = "";
      summaryError.classList.remove("is-visible");
      syncNow();
    });

    card.__esPrepareExecute = function (evt) {
      if (card.dataset.mode === "raw" || !activeController) {
        return;
      }
      const isValid = activeController.validate();
      if (!isValid) {
        evt.preventDefault();
        evt.stopPropagation();
        summaryError.textContent = "Please fill in the highlighted required or invalid fields before clicking Execute.";
        summaryError.classList.add("is-visible");
        const firstInvalid = card.querySelector(".is-invalid");
        if (firstInvalid && typeof firstInvalid.focus === "function") {
          firstInvalid.focus();
        }
        return;
      }
      const jsonString = getCurrentJsonString();
      const currentTextarea = reqSection.querySelector("textarea.body-param__text");
      syncSwaggerTextarea(currentTextarea, jsonString);
      pendingExecuteSync = {
        body: jsonString,
        ts: Date.now(),
      };
    };

    // Attach capture-phase validation and final JSON sync before Swagger UI executes.
    if (!opblock.dataset.esExecBound) {
      opblock.dataset.esExecBound = "1";
      opblock.addEventListener(
        "click",
        function (evt) {
          const execBtn = evt.target && evt.target.closest ? evt.target.closest(".btn.execute") : null;
          if (!execBtn) {
            return;
          }
          const activeCard = opblock.querySelector(".es-form-card");
          if (activeCard && typeof activeCard.__esPrepareExecute === "function") {
            activeCard.__esPrepareExecute(evt);
          }
        },
        true
      );
    }

    setMode("form", false);
  }

  function enhanceVisibleOperations() {
    document.querySelectorAll(".es-form-card").forEach(function (existingCard) {
      const section = existingCard.closest(".opblock-section-request-body");
      if (!section || !section.querySelector("textarea.body-param__text")) {
        const rawTarget = section ? section.querySelector(".body-param") : null;
        if (rawTarget) {
          rawTarget.classList.remove("es-raw-hidden");
        }
        existingCard.remove();
      }
    });

    loadSpec().then(function (spec) {
      if (!spec) {
        return;
      }
      const blocks = document.querySelectorAll("#swagger-ui .opblock.is-open");
      blocks.forEach(function (opblock) {
        const meta = extractOperationMeta(opblock);
        const schema = getRequestJsonSchema(spec, meta);
        if (schema) {
          buildBodyForm(opblock, schema, spec);
        }
      });
    });
  }

  window.__esSwaggerRequestInterceptor = function (req) {
    if (
      pendingExecuteSync &&
      Date.now() - pendingExecuteSync.ts < 1500 &&
      req &&
      req.method &&
      req.method.toUpperCase() !== "GET" &&
      req.method.toUpperCase() !== "HEAD"
    ) {
      req.body = pendingExecuteSync.body;
      req.headers = req.headers || {};
      if (!req.headers["Content-Type"] && !req.headers["content-type"]) {
        req.headers["Content-Type"] = "application/json";
      }
    }
    pendingExecuteSync = null;
    return req;
  };

  function parseAuthPayload(res) {
    if (res && res.body && typeof res.body === "object") {
      return res.body;
    }
    const raw = (res && (res.text || res.data)) || "";
    if (typeof raw === "object") {
      return raw;
    }
    if (typeof raw === "string" && raw.trim()) {
      try {
        return JSON.parse(raw);
      } catch (_err) {
        return null;
      }
    }
    return null;
  }

  function showAuthBanner(message) {
    const root = document.getElementById("swagger-ui");
    if (!root) {
      return;
    }
    let banner = document.getElementById("es-auto-auth-banner");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "es-auto-auth-banner";
      banner.className = "es-auth-banner";
      if (root.parentNode) {
        root.parentNode.insertBefore(banner, root);
      } else {
        root.appendChild(banner);
      }
    }
    banner.textContent = message;
  }

  window.__esSwaggerResponseInterceptor = function (res) {
    try {
      if (res && res.status >= 200 && res.status < 300 && res.url) {
        let pathname = "";
        try {
          pathname = new URL(res.url, window.location.origin).pathname;
        } catch (_err) {
          pathname = String(res.url);
        }
        if (
          pathname.endsWith("/api/auth/register") ||
          pathname.endsWith("/api/auth/login")
        ) {
          const payload = parseAuthPayload(res);
          if (payload && typeof payload.access_token === "string" && payload.access_token.trim()) {
            let token = payload.access_token.trim();
            if (token.toLowerCase().startsWith("bearer ")) {
              token = token.slice(7).trim();
            }
            if (window.ui && typeof window.ui.preauthorizeApiKey === "function") {
              window.ui.preauthorizeApiKey("HTTPBearer", token);
            }
            const email = payload.user && payload.user.email ? payload.user.email : "current user";
            showAuthBanner("Signed in & Swagger UI authorized automatically as " + email + ".");
          }
        }
      }
    } catch (_err) {
      // Never block Swagger UI response rendering if auto-authorize helper fails.
    }
    return res;
  };

  let enhanceTimer = null;
  function scheduleEnhance() {
    if (enhanceTimer) {
      clearTimeout(enhanceTimer);
    }
    enhanceTimer = setTimeout(enhanceVisibleOperations, 40);
  }

  document.addEventListener("DOMContentLoaded", function () {
    loadSpec();
    const target = document.getElementById("swagger-ui");
    if (target && typeof MutationObserver === "function") {
      const observer = new MutationObserver(scheduleEnhance);
      observer.observe(target, { childList: true, subtree: true });
    }
    scheduleEnhance();
  });
})();
</script>
"""


def render_swagger_ui_html(
    *,
    openapi_url: str,
    title: str,
    swagger_ui_parameters: Optional[Dict[str, Any]] = None,
) -> HTMLResponse:
    """Render Swagger UI HTML augmented with dynamic schema-driven request body forms."""
    base_response = get_swagger_ui_html(
        openapi_url=openapi_url,
        title=title,
        swagger_ui_parameters=swagger_ui_parameters,
    )
    html = bytes(base_response.body).decode("utf-8")

    # Expose ui on window and wire request/response interceptors into SwaggerUIBundle({...}).
    html = html.replace("const ui = SwaggerUIBundle(", "window.ui = SwaggerUIBundle(", 1)
    interceptor_snippet = (
        'requestInterceptor: (req) => window.__esSwaggerRequestInterceptor '
        '? window.__esSwaggerRequestInterceptor(req) : req,\n'
        '    responseInterceptor: (res) => window.__esSwaggerResponseInterceptor '
        '? window.__esSwaggerResponseInterceptor(res) : res,\n'
        '    presets: ['
    )
    if "presets: [" in html:
        html = html.replace("presets: [", interceptor_snippet, 1)

    script_block = _SWAGGER_FORM_SCRIPT_TEMPLATE.replace(
        "__OPENAPI_URL__", json.dumps(openapi_url)
    )
    if "</head>" in html:
        html = html.replace("</head>", f"{_SWAGGER_FORM_STYLE}</head>", 1)
    else:
        html = f"{_SWAGGER_FORM_STYLE}{html}"

    if "</body>" in html:
        html = html.replace("</body>", f"{script_block}</body>", 1)
    else:
        html = f"{html}{script_block}"

    return HTMLResponse(content=html, status_code=base_response.status_code)
