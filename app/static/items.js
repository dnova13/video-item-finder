// 찾은 물건 목록. 영상 시간 순서로 보여주고 검색어 수정과 삭제를 한다.
import { deleteItem, updateItem } from "./api.js";
import { shopButtons } from "./shops.js";
import { $, element, formatTime } from "./util.js";

function itemRow(item, { onOpenScene, onChanged, onError }) {
  const input = element("input", {
    value: item.query,
    maxLength: 200,
    ariaLabel: `${formatTime(item.time)} 물건의 검색어`,
  });
  const save = async () => {
    const text = input.value.trim();
    if (text === item.query) return;
    if (!text) {
      input.value = item.query;
      return;
    }
    try {
      item = await updateItem(item.id, text);
      input.value = item.query;
    } catch (error) {
      input.value = item.query;
      onError(error);
    }
  };
  input.addEventListener("change", save);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") input.blur();
  });

  const remove = element("button", {
    type: "button",
    className: "plain danger",
    textContent: "삭제",
    onclick: async () => {
      if (!confirm(`"${item.query}"을(를) 목록에서 삭제할까요?`)) return;
      try {
        await deleteItem(item.id);
        onChanged();
      } catch (error) {
        onError(error);
      }
    },
  });

  return element(
    "li",
    {},
    element("img", { src: item.image_url, alt: "", loading: "lazy", className: "thumb" }),
    element(
      "div",
      { className: "item-main" },
      element("button", {
        type: "button",
        className: "time",
        textContent: formatTime(item.time),
        title: "이 장면 열기",
        onclick: () => onOpenScene(item),
      }),
      input,
      element("div", { className: "shops" }, ...shopButtons(() => input.value)),
    ),
    remove,
  );
}

export function renderItems(items, handlers) {
  $("items").replaceChildren(...items.map((item) => itemRow(item, handlers)));
  $("items-empty").hidden = items.length > 0;
}
