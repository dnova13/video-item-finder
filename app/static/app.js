// 전체 화면의 상태를 관리한다: 영상 목록, 선택한 영상과 장면, 업로드.
import {
  deleteVideo, getInfo, getJob, listItems, listScenes, listVideos, uploadVideo,
} from "./api.js";
import { setupFinder, showScene } from "./finder.js";
import { renderItems } from "./items.js";
import { setupSettings } from "./settings.js";
import { setShops } from "./shops.js";
import { renderStrip } from "./strip.js";
import { $, confirmDelete, element, formatTime, run, toast } from "./util.js";
import { closeWebcam, freezeWebcam, isWebcamOpen, openWebcam } from "./webcam.js";

const JOB_KEY = "runningJob";
const POLL_MS = 700;
const MODEL_NOTICES = {
  fake: "가짜 모델로 실행 중입니다. 선택 영역과 검색어는 실제 물건과 관계없으니 AI를 설정해 주세요.",
  "claude-cli":
    "물건을 클릭하면 주변 이미지가 Anthropic으로 전송되고 Claude 사용량이 차감됩니다.",
  "cloud-api":
    "물건을 클릭하면 주변 이미지가 클라우드 API(HOST)로 전송되고 요금이 나올 수 있습니다.",
  ollama: "물건을 클릭하면 주변 이미지가 Ollama 서버(HOST)로 전송됩니다.",
};

const state = { videos: [], video: null, scenes: [], scene: null, items: [] };
let uploading = false;

const summary = (video) =>
  `${formatTime(video.duration)} · 장면 ${video.scene_count} · 물건 ${video.item_count}`;

function render() {
  const { videos, video, scenes, scene, items } = state;
  $("videos").replaceChildren(
    ...videos.map((entry) => {
      const poster = entry.poster_url
        ? element("img", { src: entry.poster_url, alt: "", loading: "lazy" })
        : element("span", { className: "no-poster" });
      const button = element(
        "button",
        { type: "button", title: entry.file_name, onclick: () => run(() => openVideo(entry.id)) },
        poster,
        element(
          "span",
          {},
          element("strong", { textContent: entry.file_name }),
          element("small", { textContent: summary(entry) }),
        ),
      );
      if (entry.id === video?.id) button.setAttribute("aria-current", "true");
      return element("li", {}, button);
    }),
  );

  const live = isWebcamOpen();
  $("video-header").hidden = !video || live;
  $("video-name").textContent = video?.file_name ?? "";
  $("video-info").textContent = video ? summary(video) : "";
  $("empty").hidden = Boolean(video) || live;
  $("no-scenes").hidden = !video || scenes.length > 0 || live;
  $("viewer").classList.toggle("blank", !video && !live);
  renderStrip(video, live ? [] : scenes, items, scene, openScene);
  renderItems(items, { onOpen: openItem, onChanged: refreshItems });
}

function openScene(scene) {
  state.scene = scene;
  showScene(scene);
  render();
}

function openItem(item) {
  closeWebcam();
  const scene = state.scenes.find((entry) => entry.id === item.scene_id);
  if (scene) openScene(scene);
}

async function refreshItems() {
  const id = state.video?.id;
  if (!id) return;
  const [videos, items] = await Promise.all([listVideos(), listItems(id)]);
  if (state.video?.id !== id) return;
  Object.assign(state, { videos, items, video: videos.find((entry) => entry.id === id) ?? null });
  render();
}

/** 영상을 연다. id가 없거나 사라졌으면 가장 최근 영상을 연다. */
async function openVideo(id, sceneId) {
  closeWebcam();
  const videos = await listVideos();
  const video = videos.find((entry) => entry.id === id) ?? videos[0] ?? null;
  const [scenes, items] = video
    ? await Promise.all([listScenes(video.id), listItems(video.id)])
    : [[], []];
  if (isWebcamOpen()) return;
  const scene = scenes.find((entry) => entry.id === sceneId) ?? scenes[0] ?? null;
  Object.assign(state, { videos, video, scenes, items, scene });
  showScene(scene, "영상을 추가하면 여기에서 물건을 찾을 수 있습니다.");
  render();
}

function setUploading(busy) {
  uploading = busy;
  $("file").disabled = busy;
  $("upload").classList.toggle("disabled", busy);
  $("job").hidden = !busy;
}

function showJob(text, progress) {
  $("job-text").textContent = text;
  if (progress === undefined) $("job-progress").removeAttribute("value");
  else $("job-progress").value = progress;
}

async function followJob(id) {
  setUploading(true);
  try {
    for (;;) {
      const job = await getJob(id);
      if (job.status === "failed") throw new Error(job.error);
      if (job.status === "done") break;
      showJob(
        job.status === "queued" ? "차례를 기다리는 중" : `장면 고르는 중 ${Math.round(job.progress * 100)}%`,
        job.status === "queued" ? undefined : job.progress,
      );
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
    await openVideo(id);
  } finally {
    sessionStorage.removeItem(JOB_KEY);
    setUploading(false);
  }
}

async function upload(file) {
  if (uploading) {
    toast("앞서 추가한 영상을 처리하고 있습니다. 끝난 뒤 추가해 주세요.");
    return;
  }
  setUploading(true);
  showJob("영상 저장하는 중");
  try {
    const { job_id: jobId } = await uploadVideo(file);
    // 새로고침해도 진행률을 이어서 보여주기 위해 기억한다.
    sessionStorage.setItem(JOB_KEY, jobId);
    await followJob(jobId);
  } finally {
    setUploading(false);
  }
}

$("file").addEventListener("change", (event) => {
  const [file] = event.target.files;
  event.target.value = ""; // 같은 파일을 다시 고를 수 있게 한다.
  if (file) run(() => upload(file));
});

const hasFiles = (event) => event.dataTransfer?.types.includes("Files");
addEventListener("dragover", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  $("drop").hidden = false;
});
addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) $("drop").hidden = true;
});
addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  $("drop").hidden = true;
  const [file] = event.dataTransfer.files;
  if (file) run(() => upload(file));
});

addEventListener("keydown", (event) => {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!step || event.target.closest("input, dialog") || isWebcamOpen()) return;
  const next = state.scenes[state.scenes.indexOf(state.scene) + step];
  if (!next) return;
  event.preventDefault();
  openScene(next);
});

$("delete").addEventListener("click", async () => {
  const { video } = state;
  if (!video) return;
  const message = `"${video.file_name}" 영상과 장면, 찾은 물건을 모두 삭제할까요? 되돌릴 수 없습니다.`;
  if (!(await confirmDelete(message))) return;
  await run(async () => {
    await deleteVideo(video.id);
    await openVideo();
  });
});

$("webcam-open").addEventListener("click", () => {
  if (isWebcamOpen()) return;
  openWebcam().catch((error) => {
    // 카메라를 열지 못했거나 끊겼으면 보던 화면으로 돌아간다.
    backToScene();
    toast(error.message, "error");
  });
  showScene(null, "화면을 멈추면 물건을 클릭할 수 있습니다.");
  render();
});

function backToScene() {
  showScene(state.scene, "영상을 추가하면 여기에서 물건을 찾을 수 있습니다.");
  render();
}

$("webcam-close").addEventListener("click", () => {
  closeWebcam();
  backToScene();
});

$("webcam-freeze").addEventListener("click", () =>
  run(async () => {
    try {
      const scene = await freezeWebcam();
      await openVideo(scene.video_id, scene.id);
    } catch (error) {
      backToScene();
      throw error;
    }
  }),
);

function showModel(info) {
  $("model-notice").textContent = MODEL_NOTICES[info.model_backend].replace("HOST", info.model_host);
}

setupSettings(async () => showModel(await getInfo()));

await run(async () => {
  const info = await getInfo();
  showModel(info);
  setShops(info.shops);
  setupFinder(() => run(refreshItems));
  await openVideo();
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
