// 설정 화면: 물건을 알아볼 AI를 세 가지 중에서 고른다.
import { checkSettings, getSettings, saveSettings } from "./api.js";
import { $, element, run, toast } from "./util.js";

const CHOICES = {
  "claude-cli": {
    hint: "이 컴퓨터에 설치하고 로그인한 Claude를 씁니다. 계정 사용량이 차감됩니다.",
    models: ["sonnet", "opus", "haiku"],
  },
  "cloud-api": {
    hint: "API 키로 부르고 쓴 만큼 요금을 냅니다. OpenRouter는 키 하나로 여러 회사 모델을 쓸 수 있습니다.",
    models: [
      "anthropic/claude-sonnet-5.5",
      "google/gemini-3.8-flash",
      "google/gemini-3.5-flash-lite",
      "qwen/qwen3.5-397b-a17b",
      "qwen/qwen3.7-plus",
    ],
    urls: [
      "https://openrouter.ai/api/v1",
      "https://api.openai.com/v1",
      "https://generativelanguage.googleapis.com/v1beta/openai",
    ],
  },
  ollama: {
    hint: "직접 운영하거나 빌린 서버의 모델을 씁니다. 이미지를 볼 수 있는 모델이어야 합니다.",
    models: ["qwen3.5:9b"],
    urls: ["http://127.0.0.1:11434"],
  },
};

const form = $("settings-form");
let drafts = {}; // 방식을 바꿔 가며 봐도 입력하던 값이 남도록 따로 둔다.
let backend = null;
let asked = 0;

const options = (values = []) => values.map((value) => element("option", { value }));

function keepDraft() {
  if (!backend) return;
  Object.assign(drafts[backend], {
    model: $("ai-model").value,
    base_url: $("ai-url").value,
    api_key: $("ai-key").value,
  });
}

function setStatus(text = "", tone = "") {
  asked += 1; // 값을 바꾼 뒤에 도착한 이전 확인 결과는 버린다.
  $("settings-status").textContent = text;
  $("settings-status").className = tone;
}

function show(next) {
  backend = next in CHOICES ? next : null;
  for (const radio of form.elements.backend) radio.checked = radio.value === backend;
  $("ai-fields").hidden = !backend;
  $("ai-fields").disabled = !backend;
  $("settings-check").disabled = $("settings-save").disabled = !backend;
  setStatus();
  if (!backend) return;

  const { hint, models, urls } = CHOICES[backend];
  const draft = drafts[backend];
  $("ai-hint").textContent = hint;
  $("ai-model").value = draft.model;
  $("ai-models").replaceChildren(...options(models));
  $("ai-server").hidden = !urls;
  $("ai-url").disabled = $("ai-key").disabled = !urls;
  $("ai-url").value = draft.base_url ?? "";
  $("ai-urls").replaceChildren(...options(urls));
  $("ai-key").value = draft.api_key ?? "";
  $("ai-key").placeholder = draft.has_key
    ? "저장됨 (바꿀 때만 입력)"
    : backend === "ollama" ? "서버가 요구할 때만 입력" : "API 키 붙여넣기";
}

function values() {
  keepDraft();
  const { model, base_url: baseUrl, api_key: apiKey } = drafts[backend];
  return { backend, model, base_url: baseUrl ?? "", api_key: apiKey ?? "" };
}

async function open() {
  const saved = await getSettings();
  backend = null;
  drafts = saved.choices;
  show(saved.backend);
  $("settings").showModal();
}

export function setupSettings(onSaved) {
  $("settings-open").addEventListener("click", () => run(open));
  $("settings-cancel").addEventListener("click", () => $("settings").close());
  // 닫은 뒤 입력한 키가 화면에 남지 않게 한다.
  $("settings").addEventListener("close", () => {
    $("ai-key").value = "";
    drafts = {};
    backend = null;
    setStatus();
  });

  form.addEventListener("change", (event) => {
    if (event.target.name !== "backend") return;
    keepDraft();
    show(event.target.value);
  });
  $("ai-fields").addEventListener("input", () => setStatus());

  $("settings-check").addEventListener("click", async () => {
    if (!form.reportValidity()) return;
    setStatus("시험 그림을 보내 확인하는 중입니다. 처음에는 오래 걸릴 수 있습니다.");
    const mine = asked;
    $("settings-check").disabled = true;
    try {
      const { query, seconds } = await checkSettings(values());
      if (mine === asked) setStatus(`연결됐습니다. 빨간 공 그림에 "${query}"라고 답했습니다. (${seconds}초)`, "ok");
    } catch (error) {
      if (mine === asked) setStatus(error.message, "error");
    } finally {
      $("settings-check").disabled = !backend;
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    setStatus("저장하는 중입니다.");
    $("settings-save").disabled = true;
    try {
      await saveSettings(values());
      $("settings").close();
      toast("설정을 저장했습니다. 다음 클릭부터 적용됩니다.");
      await run(onSaved);
    } catch (error) {
      setStatus(error.message, "error");
    } finally {
      $("settings-save").disabled = !backend;
    }
  });
}
