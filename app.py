import os
import logging
from collections import deque
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent
import anthropic
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

CHANNEL_SECRET = os.environ['CHANNEL_SECRET']
CHANNEL_ACCESS_TOKEN = os.environ['CHANNEL_ACCESS_TOKEN']
CLAUDE_API_KEY = os.environ['CLAUDE_API_KEY']

handler = WebhookHandler(CHANNEL_SECRET)
line_config = Configuration(access_token=CHANNEL_ACCESS_TOKEN)
claude_client = anthropic.Anthropic(api_key=CLAUDE_API_KEY)

FALLBACK_MESSAGE = 'すみません、うまく処理できませんでした。もう一度お試しください。'

MAX_HISTORY_TURNS = 5
# user_id -> deque of {"role": "user"|"assistant", "content": str}
# 注意: プロセス再起動でリセット・マルチプロセス環境では非共有（本番はRedis推奨）
_conversation_histories: dict[str, deque] = {}


@app.route('/webhook', methods=['POST'])
def webhook():
    signature = request.headers.get('X-Line-Signature', '')
    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        logger.warning('Invalid LINE signature — request rejected')
        abort(400)

    return 'OK'


@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_id = event.source.user_id
    user_text = event.message.text
    logger.info('Received message from %s: %s', user_id, user_text)

    reply_text = _ask_claude(user_id, user_text)
    _send_reply(event.reply_token, user_id, reply_text)


def _ask_claude(user_id: str, user_text: str) -> str:
    history = _conversation_histories.setdefault(
        user_id, deque(maxlen=MAX_HISTORY_TURNS * 2)
    )
    history.append({'role': 'user', 'content': user_text})
    try:
        response = claude_client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=1024,
            messages=list(history),
        )
        reply = response.content[0].text
        history.append({'role': 'assistant', 'content': reply})
        return reply
    except anthropic.RateLimitError:
        logger.warning('Claude API rate limit reached for user %s', user_id)
        history.pop()
        return FALLBACK_MESSAGE
    except anthropic.APITimeoutError:
        logger.error('Claude API timeout for user %s', user_id)
        history.pop()
        return FALLBACK_MESSAGE
    except anthropic.APIError as e:
        logger.error('Claude API error for user %s: %s', user_id, e)
        history.pop()
        return FALLBACK_MESSAGE
    except Exception as e:
        logger.error('Unexpected error in _ask_claude for user %s: %s', user_id, e)
        history.pop()
        return FALLBACK_MESSAGE


def _send_reply(reply_token: str, user_id: str, text: str) -> None:
    try:
        with ApiClient(line_config) as api_client:
            MessagingApi(api_client).reply_message(
                ReplyMessageRequest(
                    reply_token=reply_token,
                    messages=[TextMessage(text=text)],
                )
            )
    except Exception as e:
        logger.error('LINE reply failed for user %s: %s', user_id, e)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 3000))
    app.run(port=port)
