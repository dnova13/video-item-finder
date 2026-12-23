// 쇼핑몰 검색 버튼. 사용자가 누를 때만 새 탭으로 검색 페이지를 연다.
import { element } from "./util.js";

let shops = [];

export function setShops(list) {
  shops = list;
}

// 서버의 search/links.py와 같은 규칙으로 검색어를 주소에 넣는다.
export const searchUrl = (shop, query) =>
  shop.url.replace("{query}", encodeURIComponent(query.trim()));

export function shopButtons(getQuery) {
  return shops.map((shop) =>
    element("button", {
      type: "button",
      className: "shop",
      textContent: shop.name,
      title: `${shop.name}에서 검색`,
      onclick: () => {
        const query = getQuery().trim();
        if (!query) return;
        window.open(searchUrl(shop, query), "_blank", "noopener,noreferrer");
      },
    }),
  );
}
