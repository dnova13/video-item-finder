// 화면 아래의 시간줄과 장면 필름.
import { $, element, formatTime } from "./util.js";

export function renderStrip(video, scenes, items, current, onSelect) {
  const length = Math.max(video?.duration ?? 0, scenes.at(-1)?.time ?? 0) || 1;
  const at = (time) => `${Math.min(time / length, 1) * 100}%`;

  $("strip").hidden = scenes.length === 0;
  $("timeline").replaceChildren(
    ...scenes.map((scene) => {
      const mark = element("i", { className: scene.id === current?.id ? "current" : "" });
      mark.style.left = at(scene.time);
      return mark;
    }),
    ...items.map((item) => {
      const dot = element("b", { title: item.query });
      dot.style.left = at(item.time);
      return dot;
    }),
  );

  const counts = Map.groupBy(items, (item) => item.scene_id);
  $("scenes").replaceChildren(
    ...scenes.map((scene) => {
      const time = formatTime(scene.time);
      const found = counts.get(scene.id)?.length ?? 0;
      const button = element(
        "button",
        {
          type: "button",
          ariaLabel: `${time} 장면${found ? `, 찾은 물건 ${found}개` : ""}`,
          onclick: () => onSelect(scene),
        },
        element("img", { src: scene.image_url, alt: "", loading: "lazy" }),
        element("span", { textContent: time }),
      );
      if (found) button.append(element("b", { textContent: found }));
      if (scene.id === current?.id) button.setAttribute("aria-current", "true");
      return element("li", {}, button);
    }),
  );
  // scrollIntoView는 좁은 화면에서 페이지까지 움직이므로 필름만 옮긴다.
  const film = $("scenes");
  const active = film.querySelector("[aria-current]");
  if (active) {
    const [outer, inner] = [film.getBoundingClientRect(), active.getBoundingClientRect()];
    if (inner.left < outer.left) film.scrollLeft += inner.left - outer.left - 8;
    else if (inner.right > outer.right) film.scrollLeft += inner.right - outer.right + 8;
  }
}
