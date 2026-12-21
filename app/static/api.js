// 서버 JSON API 호출을 한곳에 모은다.

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인해 주세요.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = new Error(
      typeof body?.detail === "string" ? body.detail : `요청에 실패했습니다. (${response.status})`,
    );
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

export function uploadVideo(file) {
  const body = new FormData();
  body.append("file", file);
  return request("/api/videos", { method: "POST", body });
}

export const getJob = (id) => request(`/api/jobs/${id}`);
export const listVideos = () => request("/api/videos");
export const listScenes = (videoId) => request(`/api/videos/${videoId}/scenes`);
export const deleteVideo = (videoId) => request(`/api/videos/${videoId}`, { method: "DELETE" });
