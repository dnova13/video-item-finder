"""쇼핑몰 검색 주소. 서버는 쇼핑몰에 접속하지 않고 주소만 만든다."""

from dataclasses import dataclass
from urllib.parse import quote, urlsplit

PLACEHOLDER = "{query}"


@dataclass(frozen=True)
class Shop:
    id: str
    name: str
    url: str  # 검색어 자리에 {query}가 들어간 주소


def parse_shops(raw: list[dict] | None) -> tuple[Shop, ...]:
    shops: list[Shop] = []
    for entry in raw or []:
        shop = Shop(id=str(entry["id"]), name=str(entry["name"]), url=str(entry["url"]))
        if urlsplit(shop.url).scheme != "https":
            raise ValueError(f"쇼핑몰 주소는 https여야 합니다: {shop.id}")
        if shop.url.count(PLACEHOLDER) != 1:
            raise ValueError(f"쇼핑몰 주소에 {PLACEHOLDER}가 한 번 있어야 합니다: {shop.id}")
        if any(existing.id == shop.id for existing in shops):
            raise ValueError(f"쇼핑몰 id가 중복됩니다: {shop.id}")
        shops.append(shop)
    return tuple(shops)


def search_url(shop: Shop, query: str) -> str:
    """검색어를 주소에 안전하게 넣는다. 웹 화면도 같은 방식으로 주소를 만든다."""
    return shop.url.replace(PLACEHOLDER, quote(query.strip(), safe=""))
