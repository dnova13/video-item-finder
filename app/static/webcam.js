// 웹캠 미리보기. 멈춘 화면을 장면으로 저장하고, 그 뒤는 동영상과 같은 화면을 쓴다.
import { captureWebcam, startWebcam, stopWebcam, webcamFrame } from "./api.js";
import { fitStage } from "./finder.js";
import { $, run } from "./util.js";

const FRAME_MS = 60;

let session = 0; // 켤 때마다 바뀐다. 이전 반복이 뒤늦게 화면을 바꾸지 못하게 한다.
let shownId = 0;
let shownUrl = null;

function show(open, ready = false) {
  $("live-wait").hidden = !open || ready;
  $("live").hidden = !ready;
  $("live-controls").hidden = !open;
  $("webcam-freeze").disabled = !ready;
}

function release() {
  if (shownUrl) URL.revokeObjectURL(shownUrl);
  shownUrl = null;
}

async function display({ id, blob }) {
  const url = URL.createObjectURL(blob);
  const image = $("live-image");
  image.src = url;
  await image.decode();
  release();
  shownUrl = url;
  shownId = id;
  fitStage($("live"), image);
}

export const isWebcamOpen = () => !$("live-controls").hidden;

/** 화면을 멈추거나 끌 때까지 미리보기를 보여준다. */
export async function openWebcam() {
  const mine = ++session;
  shownId = 0;
  show(true);
  try {
    await startWebcam();
    while (mine === session) {
      const frame = await webcamFrame(shownId);
      if (mine !== session) return;
      if (frame) {
        await display(frame);
        if (mine === session) show(true, true);
      }
      await new Promise((resolve) => setTimeout(resolve, FRAME_MS));
    }
    // 켜지기를 기다리는 동안 껐으면 서버의 카메라도 끈다.
    if (!isWebcamOpen()) await stopWebcam();
  } catch (error) {
    if (mine !== session) return;
    closeWebcam();
    throw error;
  }
}

export function closeWebcam() {
  if (!isWebcamOpen()) return;
  session += 1;
  show(false);
  release();
  run(stopWebcam);
}

/** 지금 보이는 화면을 저장하고 카메라를 끈다. */
export async function freezeWebcam() {
  session += 1; // 더 이상 새 화면으로 바꾸지 않는다
  $("webcam-freeze").disabled = true;
  try {
    return await captureWebcam(shownId);
  } finally {
    closeWebcam();
  }
}
