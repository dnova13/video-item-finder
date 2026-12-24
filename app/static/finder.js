// 큰 화면에서 물건을 클릭하고, 오른쪽에서 설명과 검색어를 확인해 저장한다.
import { createItem, pickItem } from "./api.js";
import { shopButtons } from "./shops.js";
import { $, element, formatTime, run, toast } from "./util.js";

const LABELS = { category: "종류", color: "색", material: "재질", features: "특징", brand_text: "보이는 글자" };
const GUIDE = "화면에서 찾을 물건을 클릭하세요.";

let scene = null;
let pick = null;
let waiting = false; // 서버가 물건을 알아보는 중
let saving = false;
let onSaved = () => {};

function setStatus(text, tone = "") {
  $("status").textContent = text;
  $("status").className = tone;
}

const percent = (value) => `${value * 100}%`;

function reset() {
  pick = null;
  $("result").hidden = true;
  $("box").hidden = true;
  $("pin").hidden = true;
  $("pin").classList.remove("searching");
}

function showDescription(description) {
  $("description").replaceChildren(
    ...Object.entries(LABELS).flatMap(([key, label]) => {
      const value = [description?.[key] ?? []].flat().join(", ");
      return value
        ? [element("dt", { textContent: label }), element("dd", { textContent: value })]
        : [];
    }),
  );
}

function showResult(result) {
  const { box } = result;
  Object.assign($("box").style, {
    left: percent(box.x),
    top: percent(box.y),
    width: percent(box.width),
    height: percent(box.height),
  });
  $("box").hidden = false;
  if (result.status === "person") {
    setStatus("사람은 찾을 수 없습니다. 물건을 다시 클릭해 주세요.", "warn");
    return;
  }
  pick = result;
  setStatus(
    result.status === "manual"
      ? "설명을 만들지 못했습니다. 검색어를 직접 입력해 주세요."
      : "검색어를 확인하고 필요하면 고쳐 주세요.",
    result.status === "manual" ? "warn" : "",
  );
  $("crop").src = result.image_url;
  showDescription(result.description);
  $("query").value = result.query;
  $("result").hidden = false;
  $("query").focus({ preventScroll: true });
  // 좁은 화면에서는 결과가 아래에 있어 보이는 곳으로 옮긴다.
  $("find-title").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function find(event) {
  if (!scene) return;
  if (waiting) {
    toast("앞에서 클릭한 물건을 알아보는 중입니다. 잠시 기다려 주세요.");
    return;
  }
  const target = scene;
  const area = $("scene-image").getBoundingClientRect();
  const x = Math.min(Math.max((event.clientX - area.left) / area.width, 0), 1);
  const y = Math.min(Math.max((event.clientY - area.top) / area.height, 0), 1);
  reset();
  Object.assign($("pin").style, { left: percent(x), top: percent(y) });
  $("pin").hidden = false;
  $("pin").classList.add("searching");

  waiting = true;
  const started = Date.now();
  const tick = () => {
    if (scene === target) {
      setStatus(`물건을 알아보는 중입니다. ${Math.round((Date.now() - started) / 1000)}초`, "busy");
    }
  };
  tick();
  const timer = setInterval(tick, 1000);
  try {
    const result = await pickItem(target.id, x, y);
    // 기다리는 동안 다른 장면으로 옮겼으면 결과를 버린다.
    if (scene === target) showResult(result);
  } catch (error) {
    if (scene === target) setStatus(error.message, "error");
  } finally {
    clearInterval(timer);
    $("pin").classList.remove("searching");
    waiting = false;
  }
}

async function save(event) {
  event.preventDefault();
  const query = $("query").value.trim();
  if (!pick || saving || !query) return;
  saving = true;
  await run(async () => {
    const item = await createItem(pick.pick_id, query);
    reset();
    setStatus(GUIDE);
    toast(`${formatTime(item.time)} ${item.query} 저장했습니다`);
    onSaved(item);
  });
  saving = false;
}

$("stage").addEventListener("click", find);
$("result").addEventListener("submit", save);

export function setupFinder(saved) {
  onSaved = saved;
  $("shops").replaceChildren(...shopButtons(() => $("query").value));
}

/** 장면을 큰 화면에 보여준다. null이면 비운다. */
export function showScene(next, message = "") {
  scene = next;
  reset();
  $("stage").hidden = !scene;
  setStatus(scene ? GUIDE : message);
  if (!scene) return;
  const image = $("scene-image");
  image.onload = () => fitStage($("stage"), image);
  image.src = scene.image_url;
  image.alt = `${formatTime(scene.time)} 장면`;
}

/** 이미지 비율에 맞춰 틀의 크기를 정한다. 표시 위치가 이미지와 정확히 겹치게 하기 위해서다. */
export function fitStage(stage, image) {
  stage.style.setProperty("--ratio", image.naturalWidth / image.naturalHeight);
}
