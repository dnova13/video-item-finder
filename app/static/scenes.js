// 시작 화면: 영상 업로드, 영상 목록, 장면 목록, 찾은 물건 목록.
import {
  deleteVideo, getInfo, getJob, listItems, listScenes, listVideos, uploadVideo,
} from "./api.js";
import { renderItems } from "./items.js";
import { openPicker } from "./picker.js";
import { setShops } from "./shops.js";
import { $, element, formatTime } from "./util.js";

const JOB_KEY = "runningJob";
const POLL_MS = 1000;
const MODEL_NOTICES = {
  fake: "가짜 모델로 실행 중입니다. 잘라낸 영역과 검색어는 실제 물건과 관계없습니다.",
  "claude-cli":
    "Claude로 실행 중입니다. 물건을 클릭하면 주변 이미지가 Anthropic으로 전송되고 Claude 사용량이 차감됩니다.",
};

let videos = [];
let selectedId = null;

function showError(message) {
  $("error").textContent = message ?? "";
  $("error").hidden = !message;
}

function showJob(text, progress) {
  $("job").hidden = false;
  $("job-text").textContent = text;
  if (progress === undefined) $("job-progress").removeAttribute("value");
  else $("job-progress").value = progress;
}

function setBusy(busy) {
  $("file").disabled = busy;
  $("upload").classList.toggle("disabled", busy);
  if (!busy) $("job").hidden = true;
}

const summary = (video) =>
  `${formatTime(video.duration)} · 장면 ${video.scene_count}개 · 물건 ${video.item_count}개`;

function renderVideos() {
  $("videos").replaceChildren(
    ...videos.map((video) => {
      const button = element(
        "button",
        { type: "button", onclick: () => run(() => selectVideo(video.id)) },
        element("strong", { textContent: video.file_name }),
        element("span", { textContent: summary(video) }),
      );
      if (video.id === selectedId) button.setAttribute("aria-current", "true");
      return element("li", {}, button);
    }),
  );
}

function renderScenes(scenes) {
  $("scenes").replaceChildren(
    ...scenes.map((scene) => {
      const time = formatTime(scene.time);
      return element(
        "li",
        {},
        element(
          "button",
          { type: "button", onclick: () => openPicker(scene, onItemSaved), title: `${time} 장면에서 물건 찾기` },
          element("img", { src: scene.image_url, alt: `${time} 장면`, loading: "lazy" }),
          element("time", { textContent: time }),
        ),
      );
    }),
  );
}

async function loadItems() {
  if (!selectedId) return;
  const id = selectedId;
  const items = await listItems(id);
  if (selectedId !== id) return;
  renderItems(items, {
    onOpenScene: (item) =>
      openPicker(
        { id: item.scene_id, time: item.time, image_url: `/api/scenes/${item.scene_id}/image` },
        onItemSaved,
      ),
    onChanged: () => run(refreshCounts),
    onError: (error) => showError(error.message),
  });
}

// 물건 수가 바뀌면 영상 목록의 숫자와 물건 목록을 함께 갱신한다.
async function refreshCounts() {
  videos = await listVideos();
  renderVideos();
  const video = videos.find((item) => item.id === selectedId);
  if (video) $("video-info").textContent = summary(video);
  await loadItems();
}

function onItemSaved() {
  run(refreshCounts);
}

async function selectVideo(id) {
  selectedId = id;
  renderVideos();
  const video = videos.find((item) => item.id === id);
  $("video-header").hidden = !video;
  $("workspace").hidden = true;
  renderScenes([]);
  renderItems([], {});
  if (!video) {
    $("empty").textContent = "동영상을 추가하면 바뀐 장면이 시간 순서로 나타납니다.";
    $("empty").hidden = false;
    return;
  }
  $("video-name").textContent = video.file_name;
  $("video-info").textContent = summary(video);
  $("empty").hidden = true;
  const scenes = await listScenes(id);
  // 기다리는 동안 다른 영상을 골랐으면 늦게 온 결과를 버린다.
  if (selectedId !== id) return;
  if (scenes.length === 0) {
    $("empty").textContent = "보여줄 장면이 없습니다. 단색 화면만 있는 영상일 수 있습니다.";
    $("empty").hidden = false;
    return;
  }
  renderScenes(scenes);
  $("workspace").hidden = false;
  await loadItems();
}

async function refresh(preferredId) {
  videos = await listVideos();
  const next = videos.some((video) => video.id === preferredId) ? preferredId : videos[0]?.id;
  await selectVideo(next ?? null);
}

async function followJob(id) {
  setBusy(true);
  try {
    for (;;) {
      const job = await getJob(id);
      if (job.status === "failed") throw new Error(job.error);
      if (job.status === "done") break;
      if (job.status === "queued") showJob("차례를 기다리는 중");
      else showJob(`장면 고르는 중 ${Math.round(job.progress * 100)}%`, job.progress);
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
    await refresh(id);
  } finally {
    sessionStorage.removeItem(JOB_KEY);
    setBusy(false);
  }
}

async function upload(file) {
  setBusy(true);
  showJob("업로드 중");
  try {
    const { job_id: jobId } = await uploadVideo(file);
    // 새로고침해도 진행률을 이어서 보여주기 위해 기억한다.
    sessionStorage.setItem(JOB_KEY, jobId);
    await followJob(jobId);
  } finally {
    setBusy(false);
  }
}

async function run(action) {
  showError(null);
  try {
    await action();
  } catch (error) {
    showError(error.message);
  }
}

$("file").addEventListener("change", (event) => {
  const [file] = event.target.files;
  if (!file) return;
  run(() => upload(file));
  event.target.value = ""; // 같은 파일을 다시 고를 수 있게 한다.
});

$("delete").addEventListener("click", () => {
  const video = videos.find((item) => item.id === selectedId);
  if (!video) return;
  const message = `"${video.file_name}" 영상과 장면, 찾은 물건을 모두 삭제할까요? 되돌릴 수 없습니다.`;
  if (!confirm(message)) return;
  run(async () => {
    await deleteVideo(video.id);
    await refresh();
  });
});

await run(async () => {
  const info = await getInfo();
  setShops(info.shops);
  const notice = MODEL_NOTICES[info.model_backend];
  $("model-notice").textContent = notice ?? "";
  $("model-notice").hidden = !notice;
  await refresh();
});
const runningJob = sessionStorage.getItem(JOB_KEY);
if (runningJob) {
  await run(async () => {
    try {
      await followJob(runningJob);
    } catch (error) {
      // 서버를 다시 켜면 작업 기록이 사라지므로 404는 무시한다.
      if (error.status !== 404) throw error;
    }
  });
}
