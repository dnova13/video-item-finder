// 여러 화면에서 함께 쓰는 작은 함수.

export const $ = (id) => document.getElementById(id);

export function formatTime(seconds) {
  const total = Math.floor(seconds);
  const pad = (value) => String(value).padStart(2, "0");
  const hours = Math.floor(total / 3600);
  const rest = `${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`;
  return hours ? `${hours}:${rest}` : rest;
}

export function element(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

let toastTimer;
export function toast(message, tone = "") {
  $("toast").textContent = message;
  $("toast").className = `toast ${tone}`;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), tone === "error" ? 8000 : 3000);
}

/** 오류가 나면 화면 아래에 알린다. */
export async function run(action) {
  try {
    return await action();
  } catch (error) {
    toast(error.message, "error");
    return undefined;
  }
}

export function confirmDelete(message) {
  const dialog = $("confirm");
  $("confirm-text").textContent = message;
  dialog.returnValue = "no";
  dialog.showModal();
  return new Promise((resolve) =>
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true }),
  );
}
