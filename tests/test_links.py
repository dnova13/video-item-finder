import pytest

from app.config import load_config
from app.search.links import Shop, parse_shops, search_url

SHOP = Shop("test", "테스트", "https://shop.example/search?q={query}")


def test_검색어를_주소에_안전하게_넣는다():
    url = search_url(SHOP, " 검은색 스탠드 & 조명/A+B ")
    assert url == (
        "https://shop.example/search?q="
        "%EA%B2%80%EC%9D%80%EC%83%89%20%EC%8A%A4%ED%83%A0%EB%93%9C%20%26%20"
        "%EC%A1%B0%EB%AA%85%2FA%2BB"
    )


def test_설정의_쇼핑몰_세_곳():
    shops = load_config().shops
    assert [shop.name for shop in shops] == ["네이버쇼핑", "쿠팡", "구글 쇼핑"]
    assert all(shop.url.startswith("https://") for shop in shops)


@pytest.mark.parametrize(
    "entry",
    [
        {"id": "a", "name": "A", "url": "http://shop.example/?q={query}"},
        {"id": "a", "name": "A", "url": "https://shop.example/"},
        {"id": "a", "name": "A", "url": "https://shop.example/?q={query}&r={query}"},
    ],
)
def test_잘못된_쇼핑몰_주소는_거절(entry):
    with pytest.raises(ValueError):
        parse_shops([entry])


def test_중복된_쇼핑몰은_거절():
    entry = {"id": "a", "name": "A", "url": "https://shop.example/?q={query}"}
    with pytest.raises(ValueError):
        parse_shops([entry, entry])
