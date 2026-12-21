// 영상 업로드, 영상 목록, 장면 목록 화면.
import { deleteVideo, getJob, listScenes, listVideos, uploadVideo } from "./api.js";

const $ = (id) => document.getElementById(id);
const JOB_KEY = "runningJob";
const POLL_MS = 1000;

let videos = [];
let selectedId = null;

function formatTime(seconds) {
  const total = Math.floor(seconds);
  const pad = (value) => String(value).padStart(2, "0");
  const hours = Math.floor(total / 3600);
  const rest = `${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`;
  return hours ? `${hours}:${rest}` : rest;
}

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

function renderVideos() {
  $("videos").replaceChildren(
    ...videos.map((video) => {
      const button = document.createElement("button");
      button.type = "button";
      if (video.id === selectedId) button.setAttribute("aria-current", "true");
      const name = document.createElement("strong");
      name.textContent = video.file_name;
      const info = document.createElement("span");
      info.textContent = `${formatTime(video.duration)} · 장면 ${video.scene_count}개`;
      button.append(name, info);
      button.addEventListener("click", () => run(() => selectVideo(video.id)));
      const item = document.createElement("li");
      item.append(button);
      return item;
    }),
  );
}

function renderScenes(scenes) {
  $("scenes").replaceChildren(
    ...scenes.map((scene) => {
      const time = formatTime(scene.time);
      const image = document.createElement("img");
      image.src = scene.image_url;
      image.alt = `${time} 장면`;
      image.loading = "lazy";
      const label = document.createElement("time");
      label.textContent = time;
      const item = document.createElement("li");
      item.append(image, label);
      return item;
    }),
  );
}

async function selectVideo(id) {
  selectedId = id;
  renderVideos();
  const video = videos.find((item) => item.id === id);
  $("video-header").hidden = !video;
  renderScenes([]);
  if (!video) {
    $("empty").textContent = "동영상을 추가하면 바뀐 장면이 시간 순서로 나타납니다.";
    $("empty").hidden = false;
    return;
  }
  $("video-name").textContent = video.file_name;
  $("video-info").textContent = `${formatTime(video.duration)} · 장면 ${video.scene_count}개`;
  $("empty").hidden = true;
  const scenes = await listScenes(id);
  // 기다리는 동안 다른 영상을 골랐으면 늦게 온 결과를 버린다.
  if (selectedId !== id) return;
  renderScenes(scenes);
  $("empty").textContent = "보여줄 장면이 없습니다. 단색 화면만 있는 영상일 수 있습니다.";
  $("empty").hidden = scenes.length > 0;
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
  if (!confirm(`"${video.file_name}" 영상과 장면을 모두 삭제할까요? 되돌릴 수 없습니다.`)) return;
  run(async () => {
    await deleteVideo(video.id);
    await refresh();
  });
});

await run(() => refresh());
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
