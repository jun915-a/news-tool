# ニュース収集＋AI要約ツール（ローカル専用）

許可した RSS から記事を取得し、**PC 上の Ollama** で要約してブラウザに表示します。  
外部の AI API（OpenAI 等）には接続しません。

---

## このツールでできること

- ボタンを押すとニュースを取得（最大 5 件）
- 各記事に「タイトル」「要約（Ollama）」「URL」を表示
- RSS が取れない／Ollama が止まっているときはフォールバックで動作

---

## 別端末で動かすまでの流れ（ざっくり）

1. このフォルダ一式をコピーする（USB・社内共有・Git など）
2. Python 3 を入れる
3. 仮想環境を作り、`pip install` する
4. Ollama を入れ、モデルを用意する
5. `python main.py` でサーバー起動
6. `index.html` をブラウザで開く

以下、順番に説明します。

---

## 必要なもの

| 項目 | 内容 |
|------|------|
| OS | macOS / Windows / Linux（ローカル PC で動く想定） |
| Python | **3.10 以上**を推奨（`python3 --version` で確認） |
| ブラウザ | 一般的なブラウザ（Chrome / Edge / Safari など） |
| Ollama | ローカルで AI を動かすためのソフト（後述） |
| ネットワーク | RSS を HTTPS で取るため、通常はインターネットまたは社内経由の通信が必要 |

---

## 1. プロジェクトを別端末に持っていく

次の 3 ファイル（＋この README）が揃っていれば動きます。

```
newsTool/
├── main.py
├── requirements.txt
├── index.html
└── README.md
```

- **フォルダごとコピー**するか、ZIP にして展開してください。
- パスに日本語やスペースが入っていても多くの場合は動きますが、トラブル時は英数字のみのパスにすると安心です。

---

## 2. Python の仮想環境とパッケージのインストール

ターミナル（macOS/Linux）または PowerShell / コマンドプロンプト（Windows）を開き、**プロジェクトのフォルダに移動**します。

```bash
cd /path/to/newsTool
```

### macOS / Linux の例

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Windows の例（PowerShell）

```powershell
cd C:\path\to\newsTool
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`pip` が見つからない場合は、`python -m pip install -r requirements.txt` を試してください。

---

## 3. Ollama のインストールと事前準備

このツールは **モデルを自動ダウンロードしません**。あらかじめ Ollama とモデルを用意してください。

### 3-1. Ollama を入れる

- 公式: <https://ollama.com/> から OS 用インストーラを取得  
- または **Homebrew（macOS）** の場合:

```bash
brew install ollama
```

インストール後、ターミナルで次が通ることを確認します。

```bash
ollama --version
```

### 3-2. Ollama を起動する

ターミナルで:

```bash
ollama serve
```

（アプリ版を使う場合は、起動していればバックグラウンドで待ち受けていることが多いです。）

### 3-3. モデルを取得する（初回のみ）

`main.py` 内の `OLLAMA_MODEL` と同じ名前のモデルを pull します。  
デフォルト例:

```bash
ollama pull llama3.2:1b
```

モデル名を変えた場合は、`main.py` の次の行を編集して一致させてください。

```python
OLLAMA_MODEL: str = "llama3.2:1b"
```

### 3-4. Ollama が動いているか確認

```bash
curl http://localhost:11434/api/tags
```

JSON でモデル一覧が返れば OK です。

---

## 4. サーバー（バックエンド）の起動

**仮想環境を有効にした状態で**、プロジェクトフォルダから:

```bash
python main.py
```

次のように表示されれば成功です（ポートはデフォルト `8000`）。

```text
Uvicorn running on http://127.0.0.1:8000
```

- このウィンドウは **閉じない**でください（サーバーが止まります）。
- 止めるときは `Ctrl + C` です。

---

## 5. 画面（フロント）の開き方

### 方法 A: ファイルを直接開く（手軽）

`index.html` をダブルクリックするか、ブラウザにドラッグ＆ドロップします。

### 方法 B: ターミナルから開く（macOS）

```bash
open /path/to/newsTool/index.html
```

画面上の **「ニュースを取得」** を押すと、`http://127.0.0.1:8000/news` にアクセスして結果を表示します。

---

## 6. よくあるつまずき

| 現象 | 確認すること |
|------|----------------|
| `command not found: ollama` | Ollama を未インストール。上記「3. Ollama」を実施 |
| ブラウザで「バックエンドに接続できません」 | `python main.py` が起動しているか、`127.0.0.1:8000` か |
| 「RSS取得に失敗したためダミーデータ」 | インターネット接続、RSS URL の到達性、ファイアウォールなど |
| 要約が本文の抜粋のまま | Ollama 未起動・モデル未取得・タイムアウトなど。Ollama と `OLLAMA_MODEL` を確認 |

---

## 7. 設定を変える場所（覚えておくと便利）

| 内容 | 場所 |
|------|------|
| 取得する RSS の URL（許可リスト） | `main.py` の `ALLOWED_RSS_URLS` |
| 件数（デフォルト 5） | `main.py` の `MAX_NEWS_ITEMS` |
| Ollama のモデル名 | `main.py` の `OLLAMA_MODEL` |
| API のポート | `main.py` の `SERVER_PORT`（フロントの `index.html` 内 `API_URL` も合わせる） |

フロントの API 先を変えた場合は、`index.html` の次の行を編集します。

```javascript
const API_URL = "http://127.0.0.1:8000/news";
```

---

## セキュリティについて（簡単）

- AI は **localhost の Ollama** のみ利用（クラウド API は使いません）
- RSS はコード内の **許可リストだけ** にアクセスします
- サーバーは **127.0.0.1** にバインドし、同じ PC からのアクセスを想定しています

---

## ライセンス・利用上の注意

社内規程・情報システム部門のルールに従って利用してください。RSS の利用条件やクローリング規約は各サイトのポリシーを確認してください。
