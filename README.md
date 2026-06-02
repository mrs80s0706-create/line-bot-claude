# LINE Bot — Claude AI チャットボット / Claude AI Chatbot

---

## 概要 / Overview

**日本語**  
LINE Messaging API と Anthropic Claude API を組み合わせたチャットボット。ユーザーのメッセージを受け取り、Claude（claude-haiku-4-5）が生成した返答をLINEに返信する。直近5ターンの会話履歴をメモリ上に保持し、文脈のある会話を実現する。

**English**  
A LINE chatbot powered by Anthropic Claude API. It receives user messages via LINE Messaging API, generates responses with Claude (claude-haiku-4-5), and replies back to LINE. Conversation history (last 5 turns per user) is kept in memory for contextual replies.

---

## 技術スタック / Tech Stack

| 役割 / Role | ツール / Tool |
|---|---|
| 言語 / Language | Python 3.11+ |
| Webサーバー / Web server | Flask 3.x |
| LINE SDK | line-bot-sdk v3 (`linebot.v3`) |
| AI API | Anthropic Claude API (`anthropic`) |
| 設定管理 / Config | python-dotenv |

---

## 動作フロー / Flow

```
ユーザー (LINE)
    │  メッセージ送信
    ▼
LINE Platform
    │  POST /webhook  +  X-Line-Signature ヘッダー
    ▼
Flask Webhookサーバー (app.py)
    │  ① 署名検証 (HMAC/SHA256)  → 失敗なら 400 で拒否
    │  ② ユーザーIDとメッセージテキストを取得
    │  ③ 会話履歴 (deque) に user メッセージを追加
    ▼
Anthropic Claude API  (claude-haiku-4-5)
    │  直近5ターンの履歴を含めてリクエスト
    │  成功: assistant 返答を履歴に追加
    │  失敗: 履歴をロールバック (history.pop) → フォールバックメッセージ
    ▼
LINE Platform  (reply token で返信 / 30秒・1回限り)
    ▼
ユーザー (LINE)
    │  返答受信
```

---

## セットアップ / Setup

```bash
# 1. 仮想環境を作成・有効化
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

# 2. 依存パッケージをインストール
pip install -r requirements.txt

# 3. 環境変数ファイルを作成
cp .env.example .env
# .env をエディタで開き、各値を設定する（下記「環境変数」を参照）

# 4. サーバー起動
python app.py
```

---

## 環境変数 / Environment Variables

`.env.example` をコピーして `.env` を作成し、以下の値を設定してください。

```
CHANNEL_SECRET=         # LINE Developer Console > チャンネルシークレット
CHANNEL_ACCESS_TOKEN=   # LINE Developer Console > チャンネルアクセストークン
CLAUDE_API_KEY=         # Anthropic Console > API Keys
PORT=3000               # サーバーのポート番号（省略時 3000）
```

> **注意 / Note**: `.env` は `.gitignore` に含まれています。絶対にコミットしないでください。

---

## 既知の制限 / Known Limitations

| 制限 | 詳細 |
|---|---|
| **会話履歴はメモリ保持** | プロセスを再起動すると全ユーザーの履歴がリセットされる |
| **マルチプロセス非対応** | gunicorn 等で複数ワーカーを起動すると、ユーザーがどのワーカーに当たるかで履歴が分断される |
| **本番推奨構成** | 会話履歴を Redis または DB に保存することでこれらの制限を解消できる |
| **reply token 有効期限** | LINE からの Webhook 受信後 30 秒以内に返信しないと token が失効する |
