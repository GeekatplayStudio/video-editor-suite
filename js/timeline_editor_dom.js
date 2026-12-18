// Small DOM helpers for the timeline editor. Text always goes through text nodes, never markup.

export function h(selector, props = {}, ...children) {
    const [tag, ...classes] = selector.split(".");
    const element = document.createElement(tag || "div");
    if (classes.length) element.className = classes.map((name) => `gtl-${name}`).join(" ");
    for (const [key, value] of Object.entries(props)) {
        if (value === undefined || value === null) continue;
        if (key === "style") Object.assign(element.style, value);
        else if (key === "dataset") Object.assign(element.dataset, value);
        else if (key.startsWith("aria") || key === "role" || key === "for") element.setAttribute(key.replace(/^aria(?=[A-Z])/, "aria-").toLowerCase(), value);
        else element[key] = value;
    }
    element.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
    return element;
}

export const button = (label, onclick, props = {}) => h("button.button", { type: "button", onclick, ...props }, label);

export function select(options, value, onchange, props = {}) {
    const element = h("select.input", props, options.map(([key, label, disabled]) => h("option", { value: key, disabled: !!disabled }, label)));
    element.value = value;
    element.onchange = () => onchange(element.value);
    return element;
}

export const field = (label, control, hint) => h("label.field", { title: hint }, h("span.field-label", {}, label), control);

// Keep clicks, typing and the clipboard away from the node graph underneath.
export function isolate(element) {
    for (const type of ["pointerdown", "mousedown", "dblclick", "click", "contextmenu", "wheel", "keydown", "keyup", "keypress", "copy", "cut", "paste", "dragenter", "dragover", "drop"]) {
        element.addEventListener(type, (event) => event.stopPropagation());
    }
}

// Follow a pointer until it is released, even when the pressed element is redrawn. Escape cancels.
export function followPointer(event, { move, end, cancel }) {
    const finish = (callback) => (last) => {
        window.removeEventListener("pointermove", move, true);
        window.removeEventListener("pointerup", done, true);
        window.removeEventListener("pointercancel", abort, true);
        window.removeEventListener("keydown", key, true);
        callback?.(last);
    };
    const done = finish(end), abort = finish(cancel);
    const key = (pressed) => {
        if (pressed.key !== "Escape") return;
        pressed.preventDefault();
        pressed.stopPropagation();
        abort(pressed);
    };
    event.preventDefault();
    window.addEventListener("pointermove", move, true);
    window.addEventListener("pointerup", done, true);
    window.addEventListener("pointercancel", abort, true);
    window.addEventListener("keydown", key, true);
}

export class Modal {
    constructor(title, className = "") {
        this.titleElement = h("h2.modal-title", {}, title);
        this.body = h("div.modal-body");
        this.footer = h("div.modal-footer");
        this.panel = h("div.modal-panel", { role: "dialog", ariaModal: "true", ariaLabel: title, tabIndex: -1 },
            h("div.modal-header", {}, this.titleElement, button("✕", () => this.requestClose(), { title: "Close (Esc)", ariaLabel: "Close" })), this.body, this.footer);
        if (className) this.panel.classList.add(`gtl-${className}`);
        this.element = h("div.modal", {}, this.panel);
        isolate(this.element);
        this.element.addEventListener("keydown", (event) => this.onKey(event));
        // Redrawing can remove the focused control; keep the keyboard inside the dialog.
        this.element.addEventListener("focusout", () => setTimeout(() => {
            if (this.element.isConnected && document.activeElement === document.body) this.panel.focus();
        }));
        this.previousFocus = document.activeElement;
        document.body.append(this.element);
        this.panel.focus();
    }

    onKey(event) {
        if (event.key === "Escape") {
            event.preventDefault();
            this.requestClose();
        } else if (event.key === "Tab") {
            const items = Array.from(this.panel.querySelectorAll("button, input, select, textarea, video, a[href]")).filter((item) => !item.disabled && item.offsetParent);
            const edge = event.shiftKey ? items[0] : items.at(-1);
            if (document.activeElement === edge || document.activeElement === this.panel && event.shiftKey) {
                event.preventDefault();
                (event.shiftKey ? items.at(-1) : items[0])?.focus();
            }
        }
    }

    requestClose() {
        this.close();
    }

    close() {
        this.element.remove();
        this.previousFocus?.focus?.({ preventScroll: true });
    }
}
