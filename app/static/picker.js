// 장면에서 물건을 클릭하고, 설명과 검색어를 확인해 저장하는 창.
import { createItem, pickItem } from "./api.js";
import { shopButtons } from "./shops.js";
import { $, element, formatTime } from "./util.js";

const dialog = $("picker");
const image = $("picker-image");
const form = $("picker-form");
const query = $("picker-query");

const LABELS = { category: "종류", color: "색", material: "재질", features: "특징", brand_text: "보이는 글자" };

let scene = null;
let pick = null;
let busy = false;
let onSaved = () => {};

function setStatus(text, tone = "") {
  $("picker-status").textContent = text;
  $("picker-status").className = tone;
}

function place(node, left, top, width, height) {
  Object.assign(node.style, {
    left: `${left * 100}%`,
    top: `${top * 100}%`,
    width: width === undefined ? "" : `${width * 100}%`,
    height: height === undefined ? "" : `${height * 100}%`,
  });
  node.hidden = false;
}

function resetResult() {
  pick = null;
  form.hidden = true;
  $("picker-box").hidden = true;
  $("picker-dot").hidden = true;
}

function showDescription(description) {
  const rows = [];
  for (const [key, label] of Object.entries(LABELS)) {
    const value = Array.isArray(description[key]) ? description[key].join(", ") : description[key];
    if (value) rows.push(element("dt", { textContent: label }), element("dd", { textContent: value }));
  }
  $("picker-desc").replaceChildren(...rows);
}

function showResult(result) {
  const { box } = result;
  place($("picker-box"), box.x, box.y, box.width, box.height);
  if (result.status === "person") {
    setStatus("사람은 찾을 수 없습니다. 물건을 다시 선택해 주세요.", "warn");
    return;
  }
  pick = result;
  $("picker-crop").src = result.image_url;
  if (result.status === "manual") {
    setStatus("설명을 만들지 못했습니다. 검색어를 직접 입력해 주세요.", "warn");
    $("picker-desc").replaceChildren();
  } else {
    setStatus("검색어를 확인하고 필요하면 고쳐 주세요.");
    showDescription(result.description);
  }
  query.value = result.query;
  form.hidden = false;
  query.focus();
}

image.addEventListener("click", async (event) => {
  if (busy || !scene) return;
  const x = event.offsetX / image.clientWidth;
  const y = event.offsetY / image.clientHeight;
  resetResult();
  place($("picker-dot"), x, y);
  busy = true;
  setStatus("물건을 알아보는 중입니다. 20초 정도 걸릴 수 있습니다…");
  try {
    showResult(await pickItem(scene.id, x, y));
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    busy = false;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!pick || busy) return;
  const text = query.value.trim();
  if (!text) {
    setStatus("검색어를 입력해 주세요.", "error");
    return;
  }
  busy = true;
  try {
    const item = await createItem(pick.pick_id, text);
    resetResult();
    setStatus(`저장했습니다: ${formatTime(item.time)} ${item.query}. 다른 물건도 고를 수 있습니다.`, "ok");
    onSaved(item);
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    busy = false;
  }
});

$("picker-close").addEventListener("click", () => dialog.close());

export function openPicker(target, saved) {
  scene = target;
  onSaved = saved;
  resetResult();
  $("picker-title").textContent = `${formatTime(scene.time)} 장면`;
  image.src = scene.image_url;
  image.alt = `${formatTime(scene.time)} 장면. 물건을 클릭하세요.`;
  $("picker-shops").replaceChildren(...shopButtons(() => query.value));
  setStatus("찾을 물건을 클릭하세요.");
  dialog.showModal();
}
