"""
===============================================================================
ニュース収集＋AI要約ツール（バックエンド）
-------------------------------------------------------------------------------
【概要】
  - 許可された RSS からニュースを取得し、ローカルの Ollama で要約して
    JSON で返す FastAPI サーバーです。
  - 外部クラウドAPI（OpenAI等）には一切通信しません。
  - AI 推論は 100% ローカル（http://localhost:11434 の Ollama）で完結します。

【セキュリティ設計のポイント（なぜ安全か）】
  1. 外部AIサービスへの接続コードが存在しない（Ollama=localhostのみ）
  2. RSS 取得先は ALLOWED_RSS_URLS で定義したホワイトリストのみ
     → 任意のURLをユーザー入力として受け取らないため SSRF 等の
        リスクもありません。
  3. CORS は localhost / 127.0.0.1 からのアクセスのみ許可
  4. モデルダウンロード処理は含まない（事前セットアップ前提）
  5. ネットワーク失敗時はダミーデータで動作継続（オフライン耐性）

【起動方法】
  1. pip install -r requirements.txt
  2. （別ターミナルで）ollama serve
  3. python main.py
  4. ブラウザで index.html を開く
===============================================================================
"""

from __future__ import annotations

import logging
from typing import Any

import feedparser
import requests
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# -----------------------------------------------------------------------------
# 設定（ここを書き換えるだけで挙動を変更できます）
# -----------------------------------------------------------------------------

# ★ 許可された RSS URL のホワイトリスト
#   ここに列挙されたURLのみを取得します。変更したい場合はこのリストを編集してください。
#   （例：社内ポータルのRSS、公式テックブログのRSSなど）
ALLOWED_RSS_URLS: list[str] = [
    "https://www.publickey1.jp/atom.xml",
    "https://b.hatena.ne.jp/hotentry/it.rss",
    "https://zenn.dev/feed",
]

# 取得するニュース件数
MAX_NEWS_ITEMS: int = 5

# Ollama の接続先（必ず localhost に固定：外部通信を防ぐため）
OLLAMA_HOST: str = "http://localhost:11434"

# 使用する Ollama モデル名（事前に `ollama pull <model>` 済み前提）
# 軽量な "llama3.2:1b" や "gemma2:2b" などを推奨。環境に合わせて変更してください。
OLLAMA_MODEL: str = "llama3.2:1b"

# Ollama 呼び出し時のタイムアウト（秒）
OLLAMA_TIMEOUT_SEC: int = 60

# RSS 取得時のタイムアウト（秒）
RSS_TIMEOUT_SEC: int = 10

# 要約対象として渡す本文の最大文字数
# （長すぎるとローカルLLMでは処理が遅くなるため切り詰める）
MAX_INPUT_CHARS: int = 1200

# サーバーの待ち受けアドレス・ポート
# 0.0.0.0 ではなく 127.0.0.1 に固定することで、他PCからのアクセスを拒否します。
SERVER_HOST: str = "127.0.0.1"
SERVER_PORT: int = 8000

# -----------------------------------------------------------------------------
# ロガー設定
# -----------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(message)s",
)
logger = logging.getLogger("news-tool")


# -----------------------------------------------------------------------------
# FastAPI アプリ本体
# -----------------------------------------------------------------------------
app = FastAPI(title="News Summarizer (Local Only)", version="1.0.0")

# CORS: ローカルからのアクセスのみ許可
# file:// で開いた場合ブラウザは Origin を "null" として送るため、
# "null" も許可対象に含めています（ローカル利用のみを想定）。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost",
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://127.0.0.1:8000",
        "null",  # index.html を file:// で直接開いた場合のための許可
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


# -----------------------------------------------------------------------------
# ダミーデータ（RSS も Ollama も利用できないときのフォールバック）
# -----------------------------------------------------------------------------
DUMMY_NEWS: list[dict[str, str]] = [
    {
        "title": "【ダミー】ローカルAIニュース収集ツールがリリース",
        "summary": "RSSを取得し、ローカルLLMで要約するオフライン対応ツールが登場。外部通信を一切行わない設計で企業利用にも適する。",
        "url": "https://example.com/news/1",
    },
    {
        "title": "【ダミー】Ollamaで軽量モデルの利用が拡大",
        "summary": "llama3.2:1b や gemma2:2b などの小型モデルが、社内PCでも実用的な速度で要約を実行できるとして注目されている。",
        "url": "https://example.com/news/2",
    },
    {
        "title": "【ダミー】社内RSSハブの活用事例",
        "summary": "許可済みのRSSのみを集約し、情報システム部門の統制下でニュース共有を行う運用が広がっている。",
        "url": "https://example.com/news/3",
    },
    {
        "title": "【ダミー】オフラインでも動くニュースビューア",
        "summary": "ネットワーク障害時でもダミーデータで動作継続する設計が、BCP対応として評価されている。",
        "url": "https://example.com/news/4",
    },
    {
        "title": "【ダミー】Vanilla JS 回帰の動き",
        "summary": "軽量なUIを求めてフレームワーク非依存のVanilla JSで実装する社内ツールが増加傾向にある。",
        "url": "https://example.com/news/5",
    },
]


# -----------------------------------------------------------------------------
# Ollama 呼び出し関数
# -----------------------------------------------------------------------------
def summarize(text: str) -> str:
    """
    Ollama（ローカルLLM）で与えられたテキストを日本語要約する関数。

    - 通信先は localhost（11434）のみ。外部には一切出ません。
    - Ollama が起動していない、モデル未取得、タイムアウト等の場合は
      例外を投げるので、呼び出し側でフォールバック処理をしてください。

    Args:
        text: 要約したい本文

    Returns:
        要約テキスト（str）
    """
    # 入力が空ならそのまま空文字を返す
    if not text or not text.strip():
        return ""

    # 入力が長すぎるとローカルLLMでは遅いので切り詰める
    trimmed = text.strip()[:MAX_INPUT_CHARS]

    prompt = (
        "あなたは日本語ニュース要約アシスタントです。"
        "次の本文を日本語で2〜3文に簡潔に要約してください。"
        "前置き・箇条書き・マークダウン記号は不要で、本文の要約のみを出力してください。\n\n"
        f"本文:\n{trimmed}\n\n要約:"
    )

    # Ollama の /api/generate エンドポイントを叩く
    # stream=False を指定して一括でレスポンスを受け取る
    payload: dict[str, Any] = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            # 要約なので温度は低めに
            "temperature": 0.3,
            # 出力上限（トークン数）
            "num_predict": 256,
        },
    }

    response = requests.post(
        f"{OLLAMA_HOST}/api/generate",
        json=payload,
        timeout=OLLAMA_TIMEOUT_SEC,
    )
    response.raise_for_status()
    data = response.json()

    # Ollama は {"response": "..."} を返す
    summary = (data.get("response") or "").strip()
    return summary


# -----------------------------------------------------------------------------
# RSS 取得関数
# -----------------------------------------------------------------------------
def fetch_rss_entries() -> list[dict[str, str]]:
    """
    ALLOWED_RSS_URLS に登録された URL からのみニュースを取得する。

    - ホワイトリスト外のURLは絶対にアクセスしない（安全）
    - どれか1つでも取得成功すれば結果を返す
    - すべて失敗した場合は空リストを返す（呼び出し側でフォールバック判定）

    Returns:
        [{"title": ..., "url": ..., "content": ...}, ...]
    """
    entries: list[dict[str, str]] = []

    for rss_url in ALLOWED_RSS_URLS:
        try:
            logger.info("RSS取得開始: %s", rss_url)
            # feedparser は内部で HTTP 取得を行う。
            # requests.get で先にバイト列を取ることで、タイムアウト制御と
            # 許可URL以外への意図せぬ通信が発生していないことを明示できる。
            res = requests.get(
                rss_url,
                timeout=RSS_TIMEOUT_SEC,
                headers={"User-Agent": "LocalNewsTool/1.0"},
            )
            res.raise_for_status()
            parsed = feedparser.parse(res.content)

            for item in parsed.entries:
                # 本文として使える候補を優先順に探す
                content_text = ""
                if getattr(item, "content", None):
                    # content は list[{"value": "..."}] 形式
                    try:
                        content_text = item.content[0].get("value", "")
                    except Exception:
                        content_text = ""
                if not content_text:
                    content_text = getattr(item, "summary", "") or ""
                if not content_text:
                    content_text = getattr(item, "description", "") or ""

                entries.append(
                    {
                        "title": getattr(item, "title", "(無題)"),
                        "url": getattr(item, "link", ""),
                        "content": content_text,
                    }
                )

                # 必要件数に達したら早期終了
                if len(entries) >= MAX_NEWS_ITEMS:
                    return entries

        except Exception as e:  # noqa: BLE001
            # 1つのフィードが落ちても次へ進む
            logger.warning("RSS取得失敗 %s: %s", rss_url, e)
            continue

    return entries


# -----------------------------------------------------------------------------
# HTMLタグ除去（簡易）
# -----------------------------------------------------------------------------
def strip_html(text: str) -> str:
    """RSSの本文にHTMLタグが含まれることがあるので簡易的に除去する。"""
    if not text:
        return ""
    import re

    no_tags = re.sub(r"<[^>]+>", " ", text)
    # 連続する空白を一つに圧縮
    return re.sub(r"\s+", " ", no_tags).strip()


# -----------------------------------------------------------------------------
# API エンドポイント
# -----------------------------------------------------------------------------
@app.get("/news")
def get_news() -> dict[str, Any]:
    """
    ニュース一覧を返す API。

    流れ:
      1) 許可された RSS からニュースを取得
      2) 取れなかった → ダミーデータを返す
      3) 取れた → 各記事を Ollama で要約
      4) 要約が失敗したら本文の冒頭を要約代わりに使う

    Returns:
        {
          "source": "live" | "fallback",
          "items": [ {title, summary, url}, ... ]
        }
    """
    entries = fetch_rss_entries()

    # ---- フォールバック1: RSS が1件も取れなかった ----
    if not entries:
        logger.warning("RSS取得が全て失敗したためダミーデータを返します")
        return {"source": "fallback", "items": DUMMY_NEWS}

    items: list[dict[str, str]] = []
    ollama_available = True  # 初回失敗後は以降の呼び出しをスキップ

    for entry in entries[:MAX_NEWS_ITEMS]:
        title = entry["title"]
        url = entry["url"]
        body = strip_html(entry["content"])

        summary_text = ""

        if ollama_available:
            try:
                summary_text = summarize(body or title)
            except Exception as e:  # noqa: BLE001
                logger.warning("Ollama呼び出しに失敗: %s", e)
                ollama_available = False  # 以降はスキップして高速にフォールバック

        # ---- フォールバック2: 要約が空 or Ollama 不通 ----
        if not summary_text:
            # 本文の先頭140文字程度を要約代わりに使う
            summary_text = (body[:140] + "…") if len(body) > 140 else body
            if not summary_text:
                summary_text = "(要約を生成できませんでした)"

        items.append({"title": title, "summary": summary_text, "url": url})

    return {"source": "live", "items": items}


@app.get("/health")
def health() -> dict[str, str]:
    """ヘルスチェック用。"""
    return {"status": "ok"}


# -----------------------------------------------------------------------------
# エントリポイント
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # 127.0.0.1 に固定することで、外部ネットワークからのアクセスを物理的に拒否します。
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT)
