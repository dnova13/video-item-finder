# Video Item Finder

동영상 또는 웹캠 화면에서 선택한 물건의 검색어를 생성하고, 쇼핑몰 검색 페이지로 연결하는 로컬 웹 애플리케이션입니다.

## 기술 구성

| 구분 | 기술 |
|---|---|
| 서버 | Python 3.11 이상, FastAPI |
| 화면 | HTML, JavaScript |
| 영상 처리 | OpenCV |
| AI 실행 | PyTorch, Transformers |
| 물건 영역 분리 | SAM 3 |
| 설명 및 검색어 생성 | Qwen3.5-9B |
| 저장 | SQLite |
| 테스트 | pytest |

## 설치 및 실행

[uv](https://docs.astral.sh/uv/)가 필요합니다.

```bash
uv sync
uv run python -m app.main
```

브라우저에서 `http://127.0.0.1:8000`에 접속합니다.

## 모델 설정

기본값은 동작 확인용 가짜 모델입니다. 실제 물건을 인식하려면 [Claude Code CLI](https://code.claude.com/docs)를 설치하고 로그인한 후, 프로젝트 폴더에 `config.local.yaml` 파일을 작성합니다.

```yaml
models:
  backend: claude-cli
```

이 설정에서는 선택한 위치 주변의 이미지가 Anthropic으로 전송되며, 로그인한 계정의 사용량이 차감됩니다.

## 테스트

```bash
uv run pytest
```

## 제한 사항

- 쇼핑몰 크롤링, 자동 주문, 로그인 및 가격 비교 기능은 제공하지 않습니다.
- 얼굴 인식 및 신원 확인 기능은 제공하지 않습니다.
- AI가 생성한 설명과 검색어는 실제 물건과 다를 수 있습니다.

## 문서

- [설계 문서](DESIGN.md)
