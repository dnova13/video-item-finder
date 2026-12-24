// 찾은 물건 목록. 영상 시간 순서로 보여주고 검색어 수정과 삭제를 한다.
import { deleteItem, updateItem } from "./api.js";
import { shopButtons } from "./shops.js";
import { $, confirmDelete, element, formatTime, run } from "./util.js";

function itemRow(item, { onOpen, onChanged }) {
  const time = formatTime(item.time);
  const input = element("input", { value: item.query, maxLength: 200, ariaLabel: `${time} 물건의 검색어` });
  input.addEventListener("change", async () => {
    const query = input.value.trim();
    if (query && query !== item.query) {
      item = (await run(() => updateItem(item.id, query))) ?? item;
    }
    input.value = item.query;
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) input.blur();
  });

  const remove = async () => {
    if (!(await confirmDelete(`"${item.query}"을(를) 목록에서 삭제할까요?`))) return;
    await run(async () => {
      await deleteItem(item.id);
      await onChanged();
    });
  };

  return element(
    "li",
    {},
    element(
      "button",
      { type: "button", className: "open", title: "이 장면 보기", onclick: () => onOpen(item) },
      element("img", { src: item.image_url, alt: "", loading: "lazy" }),
      element("span", { textContent: time }),
    ),
    element(
      "div",
      {},
      input,
      element(
        "div",
        { className: "shops" },
        ...shopButtons(() => input.value),
        element("button", {
          type: "button",
          className: "remove",
          textContent: "삭제",
          ariaLabel: `${item.query} 삭제`,
          onclick: remove,
        }),
      ),
    ),
  );
}

export function renderItems(items, handlers) {
  $("items").replaceChildren(...items.map((item) => itemRow(item, handlers)));
  $("found-empty").hidden = items.length > 0;
  $("found-count").textContent = items.length || "";
}
