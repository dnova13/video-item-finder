// 서버 JSON API 호출을 한곳에 모은다.

async function request(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인해 주세요.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail) ? "입력값을 확인해 주세요." : `요청에 실패했습니다. (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

const sendJson = (url, method, body) =>
  request(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export function uploadVideo(file) {
  const body = new FormData();
  body.append("file", file);
  return request("/api/videos", { method: "POST", body });
}

export const getInfo = () => request("/api/info");
export const getSettings = () => request("/api/settings");
export const saveSettings = (values) => sendJson("/api/settings", "PUT", values);
export const checkSettings = (values) => sendJson("/api/settings/check", "POST", values);
export const getJob = (id) => request(`/api/jobs/${id}`);
export const listVideos = () => request("/api/videos");
export const listScenes = (videoId) => request(`/api/videos/${videoId}/scenes`);
export const deleteVideo = (videoId) => request(`/api/videos/${videoId}`, { method: "DELETE" });

export const pickItem = (sceneId, x, y) => sendJson(`/api/scenes/${sceneId}/pick`, "POST", { x, y });
export const createItem = (pickId, query) => sendJson("/api/items", "POST", { pick_id: pickId, query });
export const listItems = (videoId) => request(`/api/items?video_id=${encodeURIComponent(videoId)}`);
export const updateItem = (id, query) => sendJson(`/api/items/${id}`, "PATCH", { query });
export const deleteItem = (id) => request(`/api/items/${id}`, { method: "DELETE" });

export const startWebcam = () => request("/api/webcam/start", { method: "POST" });
export const stopWebcam = () => request("/api/webcam/stop", { method: "POST" });
export const captureWebcam = (frameId) =>
  sendJson("/api/webcam/capture", "POST", { frame_id: frameId });

// 새 화면이 아직 없으면 null을 돌려준다.
export async function webcamFrame(after) {
  const response = await fetch(`/api/webcam/frame?after=${after}`);
  if (response.status === 204) return null;
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? "웹캠 화면을 받지 못했습니다.");
  }
  return { id: Number(response.headers.get("X-Frame-Id")), blob: await response.blob() };
}
